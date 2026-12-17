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

import io
import json
import logging
from unittest.mock import patch

import pytest

from cloudtracelog import (
    clear_context,
    detect_gcp_project,
    is_gcp_environment,
    log_context,
    logging_setup,
    setup_logging,
)


def teardown_function() -> None:
    clear_context()


def test_setup_logging_json_respects_level_and_context() -> None:
    stream = io.StringIO()
    with patch("sys.stdout", stream):
        setup_logging(
            project_id="my-project",
            log_format="JSON",
            log_level="WARNING",
        )
        logger = logging.getLogger("arbitrary_service.worker")
        with log_context(session_id="sess-999"):
            logger.info("should be filtered out")
            logger.warning("should appear in stdout")

    lines = [line for line in stream.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["severity"] == "WARNING"
    assert entry["message"] == "should appear in stdout"
    assert entry["logger"] == "arbitrary_service.worker"
    assert entry["session_id"] == "sess-999"


def test_auto_detection_switches_to_json_on_cloud_run_and_agent_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    monkeypatch.setenv("K_SERVICE", "orders-api")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "auto-proj-123")

    assert is_gcp_environment() is True
    assert detect_gcp_project() == "auto-proj-123"

    stream = io.StringIO()
    with patch("sys.stdout", stream):
        setup_logging()
        logging.getLogger("orders").info("Cloud Run ready")

    entry = json.loads(stream.getvalue().strip())
    assert entry["severity"] == "INFO"
    assert entry["message"] == "Cloud Run ready"


def test_local_default_uses_standard_format(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "LOG_FORMAT",
        "K_SERVICE",
        "CLOUD_RUN_JOB",
        "KUBERNETES_SERVICE_HOST",
        "REASONING_ENGINE_ID",
        "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY",
        "FUNCTION_TARGET",
        "GAE_SERVICE",
    ):
        monkeypatch.delenv(var, raising=False)

    assert is_gcp_environment() is False

    stream = io.StringIO()
    with patch("sys.stdout", stream):
        logging_setup(log_level="INFO")
        with log_context(session_id="local-dev-1"):
            logging.getLogger("local_app").info("Running locally")

    output = stream.getvalue().strip()
    assert "local_app - INFO - Running locally (session_id=local-dev-1)" in output


def test_app_loggers_silences_root_while_enabling_app_debug() -> None:
    stream = io.StringIO()
    with patch("sys.stdout", stream):
        setup_logging(
            project_id="my-project",
            log_format="JSON",
            log_level="DEBUG",
            app_loggers=["my_agent"],
        )
        logging.getLogger("third_party_lib").info("noisy third party info")
        logging.getLogger("my_agent.tools").debug("agent debug message")

    lines = [line for line in stream.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["logger"] == "my_agent.tools"
    assert entry["severity"] == "DEBUG"
    assert entry["message"] == "agent debug message"


def test_explicit_overrides_and_logger_levels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("K_SERVICE", "cloudrun-svc")
    for var in (
        "GOOGLE_CLOUD_PROJECT",
        "GCP_PROJECT",
        "GCLOUD_PROJECT",
        "CLOUDSDK_CORE_PROJECT",
    ):
        monkeypatch.delenv(var, raising=False)

    assert detect_gcp_project() is None

    cfg = setup_logging(
        log_format="STANDARD",
        log_level="UNKNOWN_LEVEL",
        root_level="WARN",
        logger_levels={"": "ERROR", "uvicorn.access": "FATAL"},
        quiet_noisy_loggers=False,
    )
    assert cfg["handlers"]["console"]["formatter"] == "standard"
    assert cfg["handlers"]["console"]["level"] == "INFO"
    assert cfg["loggers"][""]["level"] == "ERROR"
    assert cfg["loggers"]["uvicorn.access"]["level"] == "CRITICAL"


def test_stdlib_extra_merges_and_overrides_context() -> None:
    stream = io.StringIO()
    with patch("sys.stdout", stream):
        setup_logging(project_id="my-project", log_format="JSON", log_level="INFO")
        logger = logging.getLogger("orders.service")
        with log_context(session_id="ambient-sess", tenant="acme"):
            logger.info(
                "Order processed",
                extra={"order_id": "ord-123", "session_id": "override-sess"},
            )

    entry = json.loads(stream.getvalue().strip())
    assert entry["message"] == "Order processed"
    assert entry["order_id"] == "ord-123"
    assert entry["tenant"] == "acme"
    assert entry["session_id"] == "override-sess"
