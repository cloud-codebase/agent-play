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

"""FastAPI entrypoint serving both ADK Reasoning Engine and A2A HTTP+JSON endpoints."""

import functools
import os
from pathlib import Path
from typing import Any

import httpx2
import httpx2

from a2a.server.agent_execution import RequestContext
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_rest_routes
from a2a.server.tasks import InMemoryPushNotificationConfigStore, InMemoryTaskStore
from a2a.types import AgentCard
from agent_card import build_agent_card_dict
from fastapi import FastAPI
from google.adk.a2a.converters.part_converter import A2APartToGenAIPartConverter
from google.adk.a2a.converters.request_converter import (
    A2A_METADATA_KEY,
    AgentRunRequest,
    convert_a2a_request_to_agent_run_request,
)
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.a2a.executor.config import A2aAgentExecutorConfig
from google.adk.cli.fast_api import get_fast_api_app
from google.adk.cli.utils.service_factory import (
    create_memory_service_from_options,
    create_session_service_from_options,
)
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.protobuf.json_format import ParseDict
from opentelemetry import propagate, trace
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

from cloudtracelog import setup_logging

APP_NAME = "docs_agent"
BASE_DIR = Path(__file__).resolve().parent


def _resolve_a2a_url() -> str:
    """Resolves the public A2A base URL for the Agent Card."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION") or os.environ.get(
        "GOOGLE_CLOUD_LOCATION"
    )
    engine_id = os.environ.get("REASONING_ENGINE_ID") or os.environ.get(
        "GOOGLE_CLOUD_AGENT_ENGINE_ID"
    )
    if project and location and engine_id:
        return (
            f"https://{location}-aiplatform.googleapis.com/v1beta1/"
            f"projects/{project}/locations/{location}/"
            f"reasoningEngines/{engine_id}/a2a"
        )
    port = os.environ.get("PORT", "8080")
    return f"http://localhost:{port}/a2a"


def _convert_a2a_request(
    request: RequestContext,
    part_converter: A2APartToGenAIPartConverter,
) -> AgentRunRequest:
    """Converts A2A request and bridges forwarded `temp:*` OAuth tokens into state_delta."""
    run_request = convert_a2a_request_to_agent_run_request(request, part_converter)
    custom_meta = (
        run_request.run_config.custom_metadata
        if run_request.run_config and run_request.run_config.custom_metadata
        else {}
    )
    a2a_meta = custom_meta.get(A2A_METADATA_KEY)
    if isinstance(a2a_meta, dict):
        forwarded_temp = {
            key: val
            for key, val in a2a_meta.items()
            if key.startswith("temp:")
            and not key.startswith("temp:_adk")
            and isinstance(val, str)
            and val
        }
        if forwarded_temp:
            run_request.state_delta = {
                **(run_request.state_delta or {}),
                **forwarded_temp,
            }
    return run_request


def _build_a2a_runner(
    *,
    session_service_uri: str | None,
    memory_service_uri: str | None,
) -> Runner:
    """Constructs the ADK Runner used by A2aAgentExecutor."""
    from docs_agent import app as docs_app

    session_service = (
        create_session_service_from_options(
            base_dir=str(BASE_DIR),
            session_service_uri=session_service_uri,
        )
        if session_service_uri
        else InMemorySessionService()
    )
    memory_service = create_memory_service_from_options(
        base_dir=str(BASE_DIR),
        memory_service_uri=memory_service_uri,
    )
    return Runner(
        app=docs_app,
        session_service=session_service,
        memory_service=memory_service,
    )


def _instrument_httpx2_tracing() -> None:
    """Propagates OTel trace context on outbound httpx2.AsyncClient requests (MCP SDK 2.x)."""
    if getattr(httpx2.AsyncClient.send, "_otel_trace_wrapped", False):
        return

    original_send = httpx2.AsyncClient.send
    tracer = trace.get_tracer("docs_agent.httpx2")

    @functools.wraps(original_send)
    async def _traced_send(
        self: httpx2.AsyncClient,
        request: httpx2.Request,
        *args: Any,
        **kwargs: Any,
    ) -> httpx2.Response:
        with tracer.start_as_current_span(
            f"{request.method} {request.url.path}",
            kind=trace.SpanKind.CLIENT,
            attributes={
                "http.request.method": request.method,
                "url.full": str(request.url),
            },
        ) as span:
            carrier: dict[str, str] = {}
            propagate.inject(carrier)
            for key, value in carrier.items():
                request.headers[key] = value
            response = await original_send(self, request, *args, **kwargs)
            span.set_attribute("http.response.status_code", response.status_code)
            return response

    _traced_send._otel_trace_wrapped = True  # type: ignore[attr-defined]
    httpx2.AsyncClient.send = _traced_send  # type: ignore[method-assign]


def create_app() -> FastAPI:
    """Creates the FastAPI app serving ADK Reasoning Engine and A2A REST routes."""
    setup_logging(app_loggers=["docs_agent", "server", "agent_card", "google_adk"])
    session_service_uri = os.environ.get("SESSION_SERVICE_URI")
    memory_service_uri = os.environ.get("MEMORY_SERVICE_URI")

    app = get_fast_api_app(
        agents_dir=str(BASE_DIR),
        session_service_uri=session_service_uri,
        memory_service_uri=memory_service_uri,
        web=False,
        a2a=False,
        otel_to_cloud=True,
        gemini_enterprise_app_name=APP_NAME,
    )

    httpx_instrumentor = HTTPXClientInstrumentor()
    if not httpx_instrumentor.is_instrumented_by_opentelemetry:
        httpx_instrumentor.instrument()
    _instrument_httpx2_tracing()

    agent_card = ParseDict(build_agent_card_dict(_resolve_a2a_url()), AgentCard())
    executor = A2aAgentExecutor(
        runner=lambda: _build_a2a_runner(
            session_service_uri=session_service_uri,
            memory_service_uri=memory_service_uri,
        ),
        config=A2aAgentExecutorConfig(request_converter=_convert_a2a_request),
    )
    request_handler = DefaultRequestHandler(
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
        push_config_store=InMemoryPushNotificationConfigStore(),
        agent_card=agent_card,
    )

    a2a_routes = [
        *create_agent_card_routes(agent_card=agent_card, card_url="/a2a/card"),
        *create_agent_card_routes(agent_card=agent_card, card_url="/a2a/v1/card"),
        *create_agent_card_routes(
            agent_card=agent_card, card_url="/.well-known/agent-card.json"
        ),
        *create_rest_routes(
            request_handler=request_handler,
            enable_v0_3_compat=True,
            path_prefix="/a2a",
        ),
    ]
    app.routes.extend(a2a_routes)
    return app
