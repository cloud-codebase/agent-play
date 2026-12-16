# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""A2A agent discovery via Agent Registry and transport/user-token header injection."""

import asyncio
import logging
import threading
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlparse

import google.auth
from a2a.client.client import ClientCallContext
from a2a.types import Message as A2AMessage
from google.adk.a2a.agent.config import (
    ParametersConfig,
    RequestInterceptor,
)
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.auth.auth_credential import (
    AuthCredential,
    AuthCredentialTypes,
    OAuth2Auth,
)
from google.adk.auth.auth_tool import AuthConfig
from google.adk.auth.credential_manager import CredentialManager
from google.adk.integrations.agent_identity import (
    GcpAuthProvider,
    GcpAuthProviderScheme,
)
from google.adk.integrations.agent_registry import AgentRegistry
from google.adk.tools.agent_tool import AgentTool
from google.auth.exceptions import DefaultCredentialsError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from .config import Config

logger = logging.getLogger(__name__)

_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
_DEFAULT_CREDENTIALS_LOCK = threading.Lock()
_DEFAULT_CREDENTIALS: Any = None


def _extract_gemini_enterprise_token(
    state: Mapping[str, Any] | dict[str, Any],
    provider_id: str,
) -> str | None:
    """Extracts a Gemini Enterprise delegated OAuth token from session state.

    Gemini Enterprise injects user OAuth tokens as `temp:<auth_id>` (often with
    a generated numeric suffix such as `temp:google-3lo-auth_1234567890`).
    """
    exact_keys = (f"temp:{provider_id}", provider_id)
    for key in exact_keys:
        val = state.get(key)
        if isinstance(val, str) and val:
            return val

    prefixes = (f"temp:{provider_id}_", f"{provider_id}_")
    for key, val in state.items():
        if key.startswith(prefixes) and isinstance(val, str) and val:
            return val

    temp_tokens = [
        val
        for key, val in state.items()
        if key.startswith("temp:")
        and not key.startswith("temp:_adk")
        and isinstance(val, str)
        and val
    ]
    if len(temp_tokens) == 1:
        return temp_tokens[0]

    return None


class _HybridGcpAuthProvider(GcpAuthProvider):
    """Uses Gemini Enterprise forwarded 3LO tokens when present, falling back to Agent Identity Auth Manager."""

    async def get_auth_credential(
        self,
        auth_config: AuthConfig,
        context: CallbackContext | None = None,
    ) -> AuthCredential:
        auth_scheme = auth_config.auth_scheme
        if (
            isinstance(auth_scheme, GcpAuthProviderScheme)
            and context is not None
            and context.session is not None
            and context.session.state
        ):
            provider_id = auth_scheme.name.rsplit("/", 1)[-1]
            ge_token = _extract_gemini_enterprise_token(
                context.session.state, provider_id
            )
            if ge_token:
                return AuthCredential(
                    auth_type=AuthCredentialTypes.OAUTH2,
                    oauth2=OAuth2Auth(access_token=ge_token),
                )

        return await super().get_auth_credential(auth_config, context)


def _is_google_api(url: str) -> bool:
    """Checks whether the URL targets a Google API HTTPS endpoint."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    return parsed.hostname == "googleapis.com" or parsed.hostname.endswith(
        ".googleapis.com"
    )


def _is_cloud_run_url(url: str) -> bool:
    """Checks whether the URL targets a Cloud Run HTTPS endpoint."""
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(
        parsed.hostname and parsed.hostname.endswith(".run.app")
    )


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _fetch_google_access_token() -> tuple[str, str | None]:
    """Fetches and caches an unbound Google Cloud OAuth access token via ADC."""
    global _DEFAULT_CREDENTIALS
    with _DEFAULT_CREDENTIALS_LOCK:
        if _DEFAULT_CREDENTIALS is None:
            _DEFAULT_CREDENTIALS, _ = google.auth.default(
                scopes=[_CLOUD_PLATFORM_SCOPE]
            )
        if not _DEFAULT_CREDENTIALS.valid or not _DEFAULT_CREDENTIALS.token:
            _DEFAULT_CREDENTIALS.refresh(Request())
        token = _DEFAULT_CREDENTIALS.token
        if not isinstance(token, str) or not token:
            raise RuntimeError("Failed to obtain Google Cloud access token from ADC.")
        return token, getattr(_DEFAULT_CREDENTIALS, "quota_project_id", None)


def _fetch_oidc_token(audience: str) -> str:
    """Fetches an OIDC ID token for Cloud Run IAM (roles/run.invoker).

    Uses metadata server / Agent Identity unbound ID tokens in cloud runtimes
    (bind_id_token=False since RemoteA2aAgent connects to standard *.run.app
    URLs over regular TLS rather than *.mtls.run.app), and falls back to user
    ADC `id_token` during local `adk web` development.
    """
    auth_req = Request()
    try:
        return id_token.fetch_id_token(auth_req, audience, bind_id_token=False)
    except DefaultCredentialsError:
        credentials, _ = google.auth.default()
        if not credentials.valid:
            credentials.refresh(auth_req)
        user_id_token = getattr(credentials, "id_token", None)
        if user_id_token:
            return user_id_token
        raise


def _transport_headers_for_url(
    endpoint_url: str, existing_headers: Mapping[str, str]
) -> dict[str, str]:
    """Builds transport IAM headers without overwriting existing auth headers."""
    if not endpoint_url:
        return {}

    existing_lower = {k.lower() for k in existing_headers}
    headers: dict[str, str] = {}

    if _is_google_api(endpoint_url):
        if "authorization" not in existing_lower:
            token, quota_project = _fetch_google_access_token()
            headers["Authorization"] = f"Bearer {token}"
            if quota_project and "x-goog-user-project" not in existing_lower:
                headers["x-goog-user-project"] = quota_project
    elif (
        _is_cloud_run_url(endpoint_url)
        and "x-serverless-authorization" not in existing_lower
    ):
        token = _fetch_oidc_token(_origin_from_url(endpoint_url))
        headers["X-Serverless-Authorization"] = f"Bearer {token}"

    return headers


def _existing_headers(parameters: ParametersConfig) -> dict[str, str]:
    """Reads outgoing HTTP headers from ClientCallContext.service_parameters."""
    ctx = parameters.client_call_context
    if ctx is None:
        return {}
    return dict(ctx.service_parameters or {})


def _merge_headers(parameters: ParametersConfig, headers: dict[str, str]) -> None:
    """Merges HTTP headers into ParametersConfig.client_call_context.service_parameters."""
    if not headers:
        return
    if parameters.client_call_context is None:
        parameters.client_call_context = ClientCallContext()
    ctx = parameters.client_call_context
    ctx.service_parameters = {**(ctx.service_parameters or {}), **headers}


def _is_allowed_agent(agent: Mapping[str, Any], allowed_agents: Sequence[str]) -> bool:
    """Matches an Agent Registry agent entry against the allowlist."""
    display_name = agent.get("displayName", "")
    agent_id = agent.get("agentId", "")
    resource_name = agent.get("name", "")
    uid = agent.get("uid", "")

    for allowed in allowed_agents:
        if allowed in (display_name, agent_id, resource_name, uid):
            return True
        if agent_id and agent_id.endswith(f":{allowed}"):
            return True
    return False


def _has_a2a_endpoint(agent: Mapping[str, Any]) -> bool:
    """Returns True if the Agent Registry record exposes an A2A card or A2A_AGENT protocol."""
    card = agent.get("card") or {}
    if card.get("type") == "A2A_AGENT_CARD" and card.get("content"):
        return True

    for protocol in agent.get("protocols") or []:
        if protocol.get("type") != "A2A_AGENT":
            continue
        for iface in protocol.get("interfaces") or []:
            if iface.get("url"):
                return True
    return False


def _agent_card_url(agent_card: Any) -> str:
    """Extracts the primary RPC URL from an A2A AgentCard."""
    if agent_card is None:
        return ""
    for iface in getattr(agent_card, "supported_interfaces", None) or []:
        url = getattr(iface, "url", None)
        if url:
            return url
    return ""


def _build_tool_description(remote_agent: RemoteA2aAgent) -> str:
    """Combines agent description with A2A skills so AgentTool routing has full context."""
    base_desc = (remote_agent.description or "").strip()
    agent_card = getattr(remote_agent, "_agent_card", None)
    skills = getattr(agent_card, "skills", None) or []

    skill_lines: list[str] = []
    for skill in skills:
        skill_name = (
            getattr(skill, "name", None) or getattr(skill, "id", None) or ""
        ).strip()
        skill_desc = (getattr(skill, "description", None) or "").strip()
        if skill_name and skill_desc:
            skill_lines.append(f"- {skill_name}: {skill_desc}")
        elif skill_name:
            skill_lines.append(f"- {skill_name}")
        elif skill_desc:
            skill_lines.append(f"- {skill_desc}")

    parts = [p for p in (base_desc,) if p]
    if skill_lines:
        parts.append("Skills:\n" + "\n".join(skill_lines))

    return "\n\n".join(parts) or f"Remote A2A agent `{remote_agent.name}`."


def _extract_forwarded_temp_state(ctx: InvocationContext) -> dict[str, str]:
    """Collects non-internal `temp:*` string tokens from session state to forward over A2A."""
    session = getattr(ctx, "session", None)
    state = getattr(session, "state", None)
    if not isinstance(state, Mapping):
        return {}
    return {
        key: val
        for key, val in state.items()
        if key.startswith("temp:")
        and not key.startswith("temp:_adk")
        and isinstance(val, str)
        and val
    }


def _attach_interceptors(remote_agent: RemoteA2aAgent, endpoint_url: str) -> None:
    """Appends transport auth and temp:* metadata forwarding interceptors."""

    async def _before_request(
        ctx: InvocationContext,
        a2a_request: A2AMessage,
        parameters: ParametersConfig,
    ) -> tuple[A2AMessage, ParametersConfig]:
        headers = await asyncio.to_thread(
            _transport_headers_for_url,
            endpoint_url,
            _existing_headers(parameters),
        )
        _merge_headers(parameters, headers)

        forwarded = _extract_forwarded_temp_state(ctx)
        if forwarded:
            parameters.request_metadata = {
                **(parameters.request_metadata or {}),
                **forwarded,
            }
        return a2a_request, parameters

    remote_agent._config = remote_agent._config.model_copy(
        update={
            "request_interceptors": [
                *(remote_agent._config.request_interceptors or []),
                RequestInterceptor(before_request=_before_request),
            ],
        }
    )


def load_a2a_agent_tools(cfg: Config) -> list[AgentTool]:
    """Resolves allowlisted A2A agents from Agent Registry as AgentTools at startup."""
    CredentialManager.register_auth_provider(_HybridGcpAuthProvider())

    if not cfg.allowed_a2a_agents:
        return []

    registry = AgentRegistry(
        project_id=cfg.project_id,
        location=cfg.location,
    )
    agents = registry.list_agents().get("agents", [])
    tools: list[AgentTool] = []

    for agent in agents:
        if not _is_allowed_agent(agent, cfg.allowed_a2a_agents):
            continue

        display_name = agent.get("displayName") or agent.get("name", "")
        if not _has_a2a_endpoint(agent):
            logger.warning(
                "Skipping allowlisted agent '%s' (%s): no A2A protocol/card registered yet.",
                display_name,
                agent.get("agentId", ""),
            )
            continue

        remote_agent = registry.get_remote_a2a_agent(
            agent["name"],
            continue_uri=cfg.oauth_continue_uri,
        )
        remote_agent.description = _build_tool_description(remote_agent)
        endpoint_url = _agent_card_url(getattr(remote_agent, "_agent_card", None))
        _attach_interceptors(remote_agent, endpoint_url)
        tools.append(AgentTool(agent=remote_agent))

    return tools
