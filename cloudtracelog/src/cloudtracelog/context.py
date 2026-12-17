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

"""Async-safe contextual logging attributes via contextvars."""

from __future__ import annotations

import contextvars
import logging
from collections.abc import Mapping
from types import TracebackType
from typing import Any

session_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "session_id", default=None
)

_context_fields_var: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "cloudtracelog_context_fields", default=None
)

_registered_context_vars: dict[str, contextvars.ContextVar[Any]] = {
    "session_id": session_id_var,
}


def register_context_var(name: str, var: contextvars.ContextVar[Any]) -> None:
    """Register an external ``ContextVar`` to be injected into every log record.

    Args:
        name: Attribute/JSON key name on emitted log records.
        var: The ``contextvars.ContextVar`` instance to read on each log call.
    """
    _registered_context_vars[name] = var


def unregister_context_var(name: str) -> None:
    """Remove a previously registered ``ContextVar``."""
    _registered_context_vars.pop(name, None)


def set_session_id(session_id: str | None) -> contextvars.Token[str | None]:
    """Convenience helper to set ``session_id_var`` and return its reset token."""
    return session_id_var.set(session_id)


def bind_context(**fields: Any) -> None:
    """Bind key-value attributes into the current async/thread execution context.

    Uses copy-on-write dictionary updates so child ``asyncio`` tasks inherit
    parent context without mutating parent state.
    """
    if not fields:
        return

    current = dict(_context_fields_var.get() or {})
    for key, value in fields.items():
        if key in _registered_context_vars:
            _registered_context_vars[key].set(value)
        if value is None:
            current.pop(key, None)
        else:
            current[key] = value
    _context_fields_var.set(current or None)


def unbind_context(*keys: str) -> None:
    """Remove specific keys from the current execution context."""
    if not keys:
        return

    current = dict(_context_fields_var.get() or {})
    for key in keys:
        current.pop(key, None)
        if key in _registered_context_vars:
            _registered_context_vars[key].set(None)
    _context_fields_var.set(current or None)


def clear_context() -> None:
    """Clear all bound context fields and reset registered ``ContextVar``s."""
    _context_fields_var.set(None)
    for var in _registered_context_vars.values():
        var.set(None)


def get_context() -> dict[str, Any]:
    """Return a snapshot of all non-None contextual fields active in this context."""
    merged: dict[str, Any] = {}
    for name, var in _registered_context_vars.items():
        val = var.get()
        if val is not None:
            merged[name] = val

    bound = _context_fields_var.get()
    if bound:
        for key, val in bound.items():
            if val is not None:
                merged[key] = val
    return merged


class log_context:
    """Scoped context manager (sync & async) for binding temporary log attributes.

    Example::

        with log_context(session_id="sess-123", tenant_id="acme"):
            logger.info("Processing request")
    """

    def __init__(self, **fields: Any) -> None:
        self._fields = fields
        self._fields_token: contextvars.Token[dict[str, Any] | None] | None = None
        self._var_tokens: list[tuple[contextvars.ContextVar[Any], contextvars.Token[Any]]] = []

    def __enter__(self) -> log_context:
        if self._fields:
            current = dict(_context_fields_var.get() or {})
            for key, value in self._fields.items():
                if key in _registered_context_vars:
                    var = _registered_context_vars[key]
                    self._var_tokens.append((var, var.set(value)))
                if value is None:
                    current.pop(key, None)
                else:
                    current[key] = value
            self._fields_token = _context_fields_var.set(current or None)

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        for var, token in reversed(self._var_tokens):
            var.reset(token)
        self._var_tokens.clear()

        if self._fields_token is not None:
            _context_fields_var.reset(self._fields_token)
            self._fields_token = None

    async def __aenter__(self) -> log_context:
        return self.__enter__()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.__exit__(exc_type, exc_val, exc_tb)


class ContextFilter(logging.Filter):
    """Logging filter that injects static and ``contextvars`` attributes into ``LogRecord``."""

    def __init__(
        self,
        name: str = "",
        static_fields: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(name)
        self._static_fields: dict[str, Any] = dict(static_fields) if static_fields else {}

    def filter(self, record: logging.LogRecord) -> bool:
        for key, value in self._static_fields.items():
            if not hasattr(record, key):
                setattr(record, key, value)

        for key, value in get_context().items():
            if not hasattr(record, key):
                setattr(record, key, value)

        return True
