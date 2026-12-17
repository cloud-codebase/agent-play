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

import asyncio
import logging

from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from starlette.middleware import Middleware

from cloudtracelog import setup_logging, setup_tracing
from docs_service.config import config
from docs_service.mcp_server import mcp

logger = logging.getLogger(__name__)

if __name__ == "__main__":
    setup_logging(
        project_id=config.project_id,
        app_loggers=["docs_service", "__main__", "fastmcp"],
        logger_levels={"mcp": "INFO"},
    )
    setup_tracing(
        service_name="docs-service",
        project_id=config.project_id,
    )
    logger.info(f"Starting MCP server on port {config.port}")
    asyncio.run(
        mcp.run_async(
            transport="streamable-http",
            host="0.0.0.0",
            port=config.port,
            stateless_http=True,
            middleware=[Middleware(OpenTelemetryMiddleware)],
            uvicorn_config={"log_config": None},
        )
    )
