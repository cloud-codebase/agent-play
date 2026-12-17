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

"""Google Cloud JSON structured formatter and human-readable local extra formatter."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

from opentelemetry import trace

ERROR_REPORTING_EVENT_TYPE = (
    "type.googleapis.com/google.devtools.clouderrorreporting.v1beta1.ReportedErrorEvent"
)

GCP_LOG_LEVELS_MAPPING: dict[str, str] = {
    "NOTSET": "DEFAULT",
    "DEBUG": "DEBUG",
    "INFO": "INFO",
    "WARNING": "WARNING",
    "WARN": "WARNING",
    "ERROR": "ERROR",
    "CRITICAL": "CRITICAL",
    "FATAL": "CRITICAL",
}

RESERVED_ATTRS: frozenset[str] = frozenset(
    {
        "args",
        "asctime",
        "color_message",  # Uvicorn ANSI duplicate message attribute
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


class StandardExtraFormatter(logging.Formatter):
    """Human-readable local formatter that appends extra attributes at the end of the line.

    Example output::

        2026-11-19 15:30:00,123 - my_app - INFO - Hello (session_id=sess-456)
    """

    def __init__(
        self,
        fmt: str | None = None,
        datefmt: str | None = None,
        style: str = "%",
        validate: bool = True,
        *,
        ignore_attrs: Iterable[str] | None = None,
    ) -> None:
        super().__init__(fmt=fmt, datefmt=datefmt, style=style, validate=validate)  # type: ignore[arg-type]
        self._ignored = RESERVED_ATTRS | frozenset(ignore_attrs or ())

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        extras = [
            f"{key}={value}" for key, value in record.__dict__.items() if key not in self._ignored
        ]
        if extras:
            return f"{formatted} ({', '.join(extras)})"
        return formatted


class GoogleCloudJSONFormatter(logging.Formatter):
    """Single-line JSON formatter adhering to Google Cloud Structured Logging conventions.

    Automatically populates:
    - ``severity``, ``message``, ``logger``, ``time`` (RFC 3339 UTC)
    - ``logging.googleapis.com/sourceLocation``
    - ``logging.googleapis.com/trace``, ``logging.googleapis.com/spanId``,
      and ``logging.googleapis.com/trace_sampled`` from the active OpenTelemetry span
    - ``logging.googleapis.com/labels`` (when static or per-record ``gcp_labels`` are supplied)
    - Exception ``stack_trace`` formatted for Google Cloud Error Reporting
    - Arbitrary ``extra={...}`` and ``contextvars`` attributes in ``jsonPayload``
    """

    def __init__(
        self,
        project_id: str | None = None,
        *,
        static_fields: Mapping[str, Any] | None = None,
        labels: Mapping[str, str] | None = None,
        include_source_location: bool = True,
        error_reporting_type: bool = False,
        ignore_attrs: Iterable[str] | None = None,
    ) -> None:
        super().__init__()
        self._project_id = project_id or None
        self._static_fields: dict[str, Any] = dict(static_fields) if static_fields else {}
        self._labels: dict[str, str] = dict(labels) if labels else {}
        self._include_source_location = include_source_location
        self._error_reporting_type = error_reporting_type
        self._ignored = RESERVED_ATTRS | frozenset(ignore_attrs or ()) | {"gcp_labels"}

    @property
    def project_id(self) -> str | None:
        """Configured Google Cloud project ID used to build trace resource paths."""
        return self._project_id

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        severity = GCP_LOG_LEVELS_MAPPING.get(record.levelname.upper(), "DEFAULT")

        log_entry: dict[str, Any] = {
            "severity": severity,
            "message": message,
            "logger": record.name,
            "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
        }

        if self._include_source_location:
            log_entry["logging.googleapis.com/sourceLocation"] = {
                "file": record.pathname,
                "line": record.lineno,
                "function": record.funcName,
            }

        for key, value in self._static_fields.items():
            if key not in log_entry:
                log_entry[key] = value

        for key, value in record.__dict__.items():
            if key not in self._ignored and key not in log_entry:
                log_entry[key] = value

        merged_labels: dict[str, str] = dict(self._labels)
        record_labels = getattr(record, "gcp_labels", None)
        if isinstance(record_labels, Mapping):
            for k, v in record_labels.items():
                merged_labels[str(k)] = str(v)
        if merged_labels and "logging.googleapis.com/labels" not in log_entry:
            log_entry["logging.googleapis.com/labels"] = merged_labels

        span = trace.get_current_span()
        span_context = span.get_span_context()
        if span_context.is_valid:
            trace_id = f"{span_context.trace_id:032x}"
            span_id = f"{span_context.span_id:016x}"
            if self._project_id:
                log_entry["logging.googleapis.com/trace"] = (
                    f"projects/{self._project_id}/traces/{trace_id}"
                )
            log_entry["logging.googleapis.com/spanId"] = span_id
            log_entry["logging.googleapis.com/trace_sampled"] = bool(
                span_context.trace_flags.sampled
            )

        if record.exc_info:
            text_trace = self.formatException(record.exc_info)
            log_entry["stack_trace"] = text_trace
            log_entry["message"] = f"{message}\n{text_trace}"
            if self._error_reporting_type:
                log_entry["@type"] = ERROR_REPORTING_EVENT_TYPE
        elif record.stack_info:
            log_entry["stack_trace"] = self.formatStack(record.stack_info)

        return json.dumps(log_entry, default=str, ensure_ascii=False)
