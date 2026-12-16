#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "google-cloud-agentplatform[agent-engines]>=2.2,<3",
#     "httpx",
# ]
# ///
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

"""Updates an existing Vertex AI Agent Engine instance with a new container image."""

import argparse
import logging
import os
import re
import sys

os.environ.setdefault("GOOGLE_API_USE_MTLS", "never")
os.environ.setdefault("GOOGLE_API_USE_MTLS_ENDPOINT", "never")
os.environ.setdefault("GOOGLE_API_USE_CLIENT_CERTIFICATE", "false")
os.environ.setdefault("CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE", "false")

import agentplatform
from agent_card import build_a2a_class_methods, build_agent_card_dict

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

_RESOURCE_NAME_RE = re.compile(
    r"^projects/(?P<project>[^/]+)/locations/(?P<region>[^/]+)/reasoningEngines/(?P<engine_id>[^/]+)$"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Update an existing Vertex AI Agent Engine instance with a container image."
    )
    parser.add_argument(
        "image_uri",
        help="Container image URI to deploy.",
    )
    parser.add_argument(
        "--reasoning-engine",
        default=os.environ.get("REASONING_ENGINE"),
        help=(
            "Full Reasoning Engine resource ID: "
            "projects/{project}/locations/{region}/reasoningEngines/{id} "
            "(defaults to REASONING_ENGINE env var)."
        ),
    )
    parser.add_argument(
        "--session-service-uri",
        default=os.environ.get("SESSION_SERVICE_URI"),
        help="Optional session service URI (defaults to SESSION_SERVICE_URI env var or agentengine:// URI).",
    )
    parser.add_argument(
        "--memory-service-uri",
        default=os.environ.get("MEMORY_SERVICE_URI"),
        help="Optional memory service URI (defaults to MEMORY_SERVICE_URI env var or agentengine:// URI).",
    )
    args = parser.parse_args()

    if not args.reasoning_engine:
        parser.error(
            "Missing required configuration: REASONING_ENGINE / --reasoning-engine"
        )

    match = _RESOURCE_NAME_RE.match(args.reasoning_engine)
    if not match:
        parser.error(
            "Invalid --reasoning-engine format. Expected: "
            "projects/{project}/locations/{region}/reasoningEngines/{id}"
        )

    args.project_id = match.group("project")
    args.region = match.group("region")
    args.short_engine_id = match.group("engine_id")
    args.resource_name = args.reasoning_engine
    return args


def main() -> int:
    args = parse_args()

    default_engine_uri = f"agentengine://{args.resource_name}"
    session_uri = args.session_service_uri or default_engine_uri
    memory_uri = args.memory_service_uri or default_engine_uri

    client = agentplatform.Client(project=args.project_id, location=args.region)

    logger.info(
        "Fetching current configuration for Reasoning Engine %s...", args.resource_name
    )
    existing_agent = client.runtimes.get(name=args.resource_name)

    env_vars: dict[str, str] = {}
    container_port = 8080
    if existing_agent.api_resource and existing_agent.api_resource.spec:
        spec = existing_agent.api_resource.spec
        if spec.deployment_spec and spec.deployment_spec.env:
            for env_item in spec.deployment_spec.env:
                if env_item.name and env_item.value is not None:
                    env_vars[env_item.name] = env_item.value
        if spec.container_spec and spec.container_spec.port:
            container_port = spec.container_spec.port

    env_vars.update(
        {
            "REASONING_ENGINE_ID": args.short_engine_id,
            "SESSION_SERVICE_URI": session_uri,
            "MEMORY_SERVICE_URI": memory_uri,
        }
    )

    a2a_url = (
        f"https://{args.region}-aiplatform.googleapis.com/v1beta1/"
        f"{args.resource_name}/a2a"
    )
    agent_card = build_agent_card_dict(a2a_url)
    class_methods = build_a2a_class_methods(agent_card)

    logger.info(
        "Updating Reasoning Engine %s with image %s (port: %s, env keys: %s, a2a_url: %s)...",
        args.resource_name,
        args.image_uri,
        container_port,
        list(env_vars.keys()),
        a2a_url,
    )

    updated_agent = client.runtimes.update(
        name=args.resource_name,
        config={
            "agent_framework": "google-adk",
            "agent_card": agent_card,
            "class_methods": class_methods,
            "container_spec": {
                "image_uri": args.image_uri,
                "port": container_port,
            },
            "env_vars": env_vars,
        },
    )

    logger.info(
        "Successfully updated Reasoning Engine: %s", updated_agent.api_resource.name
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
