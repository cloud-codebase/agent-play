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

"""Hybrid Memory Bank callbacks: session-start profile preload + per-turn ingestion."""

import logging

from google.adk.agents.callback_context import CallbackContext

logger = logging.getLogger(__name__)

_PROFILE_LOADED_KEY = "_memory_profile_loaded"
_PROFILE_TEXT_KEY = "user_memory_profile"
_LAST_INGESTED_IDX_KEY = "_memory_last_ingested_event_idx"

_PROFILE_QUERY = (
    "user profile role preferences communication style explicit instructions "
    "interest areas"
)


def _extract_memory_lines(memories: list) -> list[str]:
    """Extracts readable text lines from MemoryEntry objects."""
    lines: list[str] = []
    for memory in memories:
        content = getattr(memory, "content", None)
        if not content or not getattr(content, "parts", None):
            continue
        text = " ".join(
            part.text.strip()
            for part in content.parts
            if getattr(part, "text", None) and part.text.strip()
        )
        if text:
            lines.append(f"- {text}")
    logger.debug("Extracted memory", extra={"memory_lines": lines})
    return lines


async def load_user_profile_memory(callback_context: CallbackContext) -> None:
    """Loads baseline user profile & preferences once at the start of a session."""
    if callback_context.state.get(_PROFILE_LOADED_KEY):
        return

    callback_context.state[_PROFILE_LOADED_KEY] = True
    callback_context.state[_PROFILE_TEXT_KEY] = ""

    try:
        response = await callback_context.search_memory(_PROFILE_QUERY)
    except ValueError:
        # Memory service not configured (e.g. local adk run without --memory_service_uri).
        logger.debug("Memory service not configured; skipping profile preload.")
        return
    except Exception:
        logger.warning("Failed to preload user profile from Memory Bank", exc_info=True)
        return

    lines = _extract_memory_lines(response.memories or [])
    if lines:
        callback_context.state[_PROFILE_TEXT_KEY] = (
            "Known user profile and preferences from previous sessions:\n"
            + "\n".join(lines)
        )


async def ingest_turn_to_memory(callback_context: CallbackContext) -> None:
    """Streams new turn events to Memory Bank's IngestEvents buffer.

    Memory extraction is triggered automatically server-side by the Reasoning
    Engine's `generation_trigger_config` (idle duration & overlap window).
    """
    session = callback_context.session
    last_idx = int(callback_context.state.get(_LAST_INGESTED_IDX_KEY, 0))
    events = session.events
    if last_idx >= len(events):
        return

    new_events = events[last_idx:]
    try:
        logger.debug("Ingesting %d events into memory", len(new_events))
        await callback_context.add_events_to_memory(events=new_events)
    except ValueError:
        logger.debug("Memory service not configured; skipping event ingestion.")
        return
    except Exception:
        logger.warning(
            "Failed to ingest %d event(s) into Memory Bank",
            len(new_events),
            exc_info=True,
        )
        return

    callback_context.state[_LAST_INGESTED_IDX_KEY] = len(events)
