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

"""MCP server discovery via Agent Registry and Cloud Run IAM header injection."""

import threading
import time
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse

import google.auth
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.readonly_context import ReadonlyContext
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
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from google.auth.exceptions import DefaultCredentialsError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from .config import Config

# GCP OIDC ID tokens are valid for 60 minutes; cache for 50 minutes so
# X-Serverless-Authorization stays stable for ADK's MCP session & tool-list caches.
_OIDC_TOKEN_TTL_SECONDS = 3000.0
_TOOL_LIST_CACHE_TTL_SECONDS = 300.0
_OIDC_TOKEN_CACHE: dict[str, tuple[str, float]] = {}
_OIDC_TOKEN_LOCK = threading.Lock()


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _fetch_oidc_token(audience: str) -> str:
    """Fetches (and caches) an OIDC ID token for Cloud Run IAM (roles/run.invoker).

    Uses metadata server / Agent Identity unbound ID tokens in cloud runtimes
    (bind_id_token=False since McpToolset connects to standard *.run.app URLs
    over regular TLS rather than *.mtls.run.app), and falls back to user ADC
    `id_token` during local `adk web` development.
    """
    with _OIDC_TOKEN_LOCK:
        now = time.monotonic()
        cached = _OIDC_TOKEN_CACHE.get(audience)
        if cached is not None and cached[1] > now:
            return cached[0]

        auth_req = Request()
        try:
            token = id_token.fetch_id_token(auth_req, audience, bind_id_token=False)
        except DefaultCredentialsError:
            credentials, _ = google.auth.default()
            if not credentials.valid:
                credentials.refresh(auth_req)
            user_id_token = getattr(credentials, "id_token", None)
            if user_id_token:
                token = user_id_token
            else:
                raise

        _OIDC_TOKEN_CACHE[audience] = (token, now + _OIDC_TOKEN_TTL_SECONDS)
        return token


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


def _make_serverless_header_provider(
    audience: str,
) -> Callable[[ReadonlyContext], dict[str, str]]:
    def header_provider(_context: ReadonlyContext) -> dict[str, str]:
        token = _fetch_oidc_token(audience)
        return {"X-Serverless-Authorization": f"Bearer {token}"}

    return header_provider


def load_mcp_toolsets(cfg: Config) -> list[McpToolset]:
    """Resolves allowlisted MCP servers from Agent Registry at startup."""
    CredentialManager.register_auth_provider(_HybridGcpAuthProvider())

    discovery_registry = AgentRegistry(
        project_id=cfg.project_id,
        location=cfg.location,
    )
    servers = discovery_registry.list_mcp_servers().get("mcpServers", [])
    toolsets: list[McpToolset] = []

    for server in servers:
        interfaces = server.get("interfaces", [])
        if not interfaces:
            continue

        mcp_server_id = server.get("mcpServerId", "")
        display_name = server.get("displayName", "")
        if not any(
            mcp_server_id.endswith(f":agentregistry:services:{allowed}")
            or display_name == allowed
            for allowed in cfg.allowed_mcp_servers
        ):
            continue

        endpoint_url = interfaces[0].get("url", "")
        header_provider = (
            _make_serverless_header_provider(_origin_from_url(endpoint_url))
            if endpoint_url.startswith("https://")
            else None
        )

        server_registry = AgentRegistry(
            project_id=cfg.project_id,
            location=cfg.location,
            header_provider=header_provider,
        )
        toolset = server_registry.get_mcp_toolset(
            server["name"],
            continue_uri=cfg.oauth_continue_uri,
        )
        toolset._tool_list_cache_ttl_seconds = _TOOL_LIST_CACHE_TTL_SECONDS
        toolsets.append(toolset)

    return toolsets
