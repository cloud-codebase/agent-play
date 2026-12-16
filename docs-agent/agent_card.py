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

"""Shared A2A Agent Card definition for docs-agent (zero third-party dependencies).

Kept at the repository root alongside `server.py` and `deploy.py` so both the
runtime server and the standalone Cloud Build `deploy.py` script can build the
identical Agent Card without importing `docs_agent` (which initializes MCP
toolsets at import time).
"""

import json
from typing import Any

_A2A_METHOD_NAMES: tuple[str, ...] = (
    "on_message_send",
    "on_message_send_stream",
    "on_get_task",
    "on_list_tasks",
    "on_cancel_task",
    "on_subscribe_to_task",
    "on_create_task_push_notification_config",
    "on_get_task_push_notification_config",
    "on_list_task_push_notification_configs",
    "on_delete_task_push_notification_config",
)


def build_agent_card_dict(a2a_url: str) -> dict[str, Any]:
    """Builds the A2A v1.0 Agent Card dictionary for docs-agent."""
    return {
        "name": "docs-agent",
        "description": (
            "Answers company product and customer documentation questions "
            "grounded in company knowledge bases."
        ),
        "version": "1.0.0",
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "capabilities": {
            "streaming": True,
        },
        "supportedInterfaces": [
            {
                "url": a2a_url,
                "protocolBinding": "HTTP+JSON",
                "protocolVersion": "1.0",
            }
        ],
        "skills": [
            {
                "id": "query_product_docs",
                "name": "Product Documentation Search",
                "description": (
                    "Searches public company product documentation (Cloud Profiler, "
                    "Cloud Trace, RouterOS) and returns grounded answers."
                ),
                "tags": ["documentation", "product", "technical"],
                "examples": [
                    "How does Cloud Trace sampling work?",
                    "How do I configure RouterOS CAPsMAN?",
                ],
            },
            {
                "id": "query_customer_docs",
                "name": "Customer Documentation Search",
                "description": (
                    "Searches ACL-protected customer documentation and invoices "
                    "using the requesting user's delegated identity."
                ),
                "tags": ["customer", "invoices", "acl"],
                "examples": [
                    "Find the latest invoice for Cortland.",
                    "What were the charges on the NXCraft invoice in October?",
                ],
            },
        ],
    }


def build_a2a_class_methods(agent_card: dict[str, Any]) -> list[dict[str, Any]]:
    """Builds Vertex AI ReasoningEngine `spec.class_methods` for A2A endpoints."""
    card_json = json.dumps(agent_card, indent=2)
    return [
        {
            "name": method_name,
            "api_mode": "a2a_extension",
            "a2a_agent_card": card_json,
            "parameters": {
                "type": "object",
                "properties": {},
                "required": ["request", "context"],
            },
        }
        for method_name in _A2A_METHOD_NAMES
    ]
