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

from __future__ import annotations

import json
import logging
import sys

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from cloudtracelog import (
    ERROR_REPORTING_EVENT_TYPE,
    GoogleCloudJSONFormatter,
    StandardExtraFormatter,
    clear_context,
)

_PROVIDER = TracerProvider()
trace.set_tracer_provider(_PROVIDER)


def teardown_function() -> None:
    clear_context()


def test_json_formatter_outputs_gcp_structured_log() -> None:
    formatter = GoogleCloudJSONFormatter(
        project_id="test-proj",
        static_fields={"service": "billing"},
        labels={"env": "prod"},
    )
    record = logging.LogRecord(
        name="my_app.tools.query",
        level=logging.WARNING,
        pathname="/app/my_app/tools/query.py",
        lineno=42,
        msg="Warning message %s",
        args=("arg1",),
        exc_info=None,
        func="query_logs",
    )
    record.session_id = "sess-123"
    record.gcp_labels = {"tenant": "acme"}

    payload = json.loads(formatter.format(record))

    assert payload["severity"] == "WARNING"
    assert payload["message"] == "Warning message arg1"
    assert payload["logger"] == "my_app.tools.query"
    assert payload["session_id"] == "sess-123"
    assert payload["service"] == "billing"
    assert payload["logging.googleapis.com/labels"] == {"env": "prod", "tenant": "acme"}
    assert payload["logging.googleapis.com/sourceLocation"] == {
        "file": "/app/my_app/tools/query.py",
        "line": 42,
        "function": "query_logs",
    }
    assert "time" in payload


def test_json_formatter_extracts_opentelemetry_span() -> None:
    formatter = GoogleCloudJSONFormatter(project_id="my-gcp-project")
    tracer = trace.get_tracer("cloudtracelog-test")

    with tracer.start_as_current_span("handle-request") as span:
        ctx = span.get_span_context()
        expected_trace = f"projects/my-gcp-project/traces/{ctx.trace_id:032x}"
        expected_span = f"{ctx.span_id:016x}"

        record = logging.LogRecord(
            name="my_app",
            level=logging.INFO,
            pathname="/app/main.py",
            lineno=10,
            msg="Inside span",
            args=(),
            exc_info=None,
        )
        payload = json.loads(formatter.format(record))

    assert payload["logging.googleapis.com/trace"] == expected_trace
    assert payload["logging.googleapis.com/spanId"] == expected_span
    assert payload["logging.googleapis.com/trace_sampled"] is True


def test_json_formatter_formats_exception_single_line() -> None:
    formatter = GoogleCloudJSONFormatter(
        project_id="test-proj",
        error_reporting_type=True,
    )
    try:
        raise ValueError("boom")
    except ValueError:
        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="my_app",
        level=logging.ERROR,
        pathname="/app/main.py",
        lineno=99,
        msg="Failed operation",
        args=(),
        exc_info=exc_info,
    )
    raw = formatter.format(record)
    assert "\n" not in raw

    payload = json.loads(raw)
    assert payload["severity"] == "ERROR"
    assert "ValueError: boom" in payload["stack_trace"]
    assert payload["message"].startswith("Failed operation\nTraceback")
    assert payload["@type"] == ERROR_REPORTING_EVENT_TYPE


def test_standard_extra_formatter_ignores_uvicorn_color_message() -> None:
    formatter = StandardExtraFormatter(fmt="%(levelname)s - %(message)s")
    record = logging.LogRecord(
        name="uvicorn.error",
        level=logging.INFO,
        pathname="/app/server.py",
        lineno=10,
        msg="Hello",
        args=(),
        exc_info=None,
    )
    record.session_id = "sess-456"
    record.color_message = "\x1b[32mHello\x1b[0m"

    formatted = formatter.format(record)
    assert formatted == "INFO - Hello (session_id=sess-456)"


def test_formatter_edge_cases_no_extras_and_stack_info() -> None:
    std_formatter = StandardExtraFormatter(fmt="%(levelname)s - %(message)s")
    plain_record = logging.LogRecord(
        name="app",
        level=logging.INFO,
        pathname="/app/main.py",
        lineno=1,
        msg="No extras",
        args=(),
        exc_info=None,
    )
    assert std_formatter.format(plain_record) == "INFO - No extras"

    json_formatter = GoogleCloudJSONFormatter(
        project_id=None,
        include_source_location=False,
    )
    assert json_formatter.project_id is None

    tracer = trace.get_tracer("cloudtracelog-no-proj")
    with tracer.start_as_current_span("span-without-project"):
        stack_record = logging.LogRecord(
            name="app",
            level=logging.INFO,
            pathname="/app/main.py",
            lineno=5,
            msg="With stack",
            args=(),
            exc_info=None,
            sinfo="Stack (most recent call last):\n  File 'main.py', line 5",
        )
        payload = json.loads(json_formatter.format(stack_record))

    assert "logging.googleapis.com/sourceLocation" not in payload
    assert "logging.googleapis.com/trace" not in payload
    assert "logging.googleapis.com/spanId" in payload
    assert "Stack (most recent call last)" in payload["stack_trace"]
