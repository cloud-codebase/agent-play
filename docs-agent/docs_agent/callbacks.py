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

import logging
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from cloudtracelog import bind_context, unbind_context

logger = logging.getLogger(__name__)


def before_agent_log(callback_context: CallbackContext) -> types.Content | None:
    session = getattr(callback_context, "session", None)
    session_id = getattr(session, "id", None) if session is not None else None
    user_id = getattr(callback_context, "user_id", None)
    invocation_id = getattr(callback_context, "invocation_id", None)

    context_attrs = {
        k: v
        for k, v in (
            ("session_id", session_id),
            ("user_id", user_id),
            ("invocation_id", invocation_id),
        )
        if v
    }
    if context_attrs:
        bind_context(**context_attrs)

    logger.info(
        "Agent %s starting",
        callback_context.agent_name,
        extra={"agent_name": callback_context.agent_name},
    )
    return None


def after_agent_log(callback_context: CallbackContext) -> types.Content | None:
    extra: dict[str, Any] = {"agent_name": callback_context.agent_name}
    logger.info(
        "Agent %s finishing",
        callback_context.agent_name,
        extra=extra,
    )
    unbind_context("session_id", "user_id", "invocation_id")
    return None


def before_tool_log(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> dict[str, Any] | None:
    logger.info(
        "Agent %s, tool %s starting",
        tool_context.agent_name,
        tool.name,
        extra={"agent_name": tool_context.agent_name, "tool_name": tool.name},
    )
    return None


def after_tool_log(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    extra: dict[str, Any] = {
        "agent_name": tool_context.agent_name,
        "tool_name": tool.name,
    }
    logger.info(
        "Agent %s, tool %s finishing",
        tool_context.agent_name,
        tool.name,
        extra=extra,
    )
    return None
