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

import builtins
import sys
import types
from unittest.mock import MagicMock

import pytest
from opentelemetry.sdk.trace import TracerProvider

from cloudtracelog import setup_tracing
from cloudtracelog.tracing import GCP_OTLP_TRACES_ENDPOINT


def _install_fake_gcp_otel_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[MagicMock, MagicMock, MagicMock]:
    fake_creds = MagicMock(name="credentials")
    google_auth_mod = types.ModuleType("google.auth")
    google_auth_default = MagicMock(return_value=(fake_creds, "adc-proj"))
    google_auth_mod.default = google_auth_default  # type: ignore[attr-defined]

    google_mod = types.ModuleType("google")
    google_mod.auth = google_auth_mod  # type: ignore[attr-defined]

    requests_mod = types.ModuleType("google.auth.transport.requests")
    auth_session_cls = MagicMock(name="AuthorizedSession")
    requests_mod.AuthorizedSession = auth_session_cls  # type: ignore[attr-defined]

    exporter_cls = MagicMock(name="OTLPSpanExporter")
    exporter_mod = types.ModuleType("opentelemetry.exporter.otlp.proto.http.trace_exporter")
    exporter_mod.OTLPSpanExporter = exporter_cls  # type: ignore[attr-defined]

    propagator_cls = MagicMock(name="CloudTraceFormatPropagator")
    propagator_mod = types.ModuleType("opentelemetry.propagators.cloud_trace_propagator")
    propagator_mod.CloudTraceFormatPropagator = propagator_cls  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "google", google_mod)
    monkeypatch.setitem(sys.modules, "google.auth", google_auth_mod)
    monkeypatch.setitem(sys.modules, "google.auth.transport.requests", requests_mod)
    monkeypatch.setitem(
        sys.modules, "opentelemetry.exporter.otlp.proto.http.trace_exporter", exporter_mod
    )
    monkeypatch.setitem(
        sys.modules, "opentelemetry.propagators.cloud_trace_propagator", propagator_mod
    )
    return exporter_cls, auth_session_cls, fake_creds


def test_setup_tracing_local_skips_gcp_exporter(monkeypatch: pytest.MonkeyPatch) -> None:
    exporter_cls, _, _ = _install_fake_gcp_otel_modules(monkeypatch)
    for var in (
        "K_SERVICE",
        "CLOUD_RUN_JOB",
        "KUBERNETES_SERVICE_HOST",
        "REASONING_ENGINE_ID",
        "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY",
        "FUNCTION_TARGET",
        "GAE_SERVICE",
    ):
        monkeypatch.delenv(var, raising=False)

    provider = setup_tracing(service_name="my-service", project_id="proj-1")

    assert isinstance(provider, TracerProvider)
    assert provider.resource.attributes["service.name"] == "my-service"
    assert provider.resource.attributes["gcp.project_id"] == "proj-1"
    exporter_cls.assert_not_called()


def test_setup_tracing_gcp_env_enables_otlp_exporter(monkeypatch: pytest.MonkeyPatch) -> None:
    exporter_cls, auth_session_cls, fake_creds = _install_fake_gcp_otel_modules(monkeypatch)
    monkeypatch.setenv("K_SERVICE", "docs-service")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "auto-proj")

    provider = setup_tracing(service_name="docs-service")

    assert isinstance(provider, TracerProvider)
    assert provider.resource.attributes["gcp.project_id"] == "auto-proj"
    auth_session_cls.assert_called_once_with(fake_creds)
    exporter_cls.assert_called_once_with(
        endpoint=GCP_OTLP_TRACES_ENDPOINT,
        session=auth_session_cls.return_value,
    )


def test_setup_tracing_missing_extra_raises_helpful_error(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("opentelemetry.exporter.otlp"):
            raise ImportError("No module named 'opentelemetry.exporter.otlp'")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.delitem(
        sys.modules, "opentelemetry.exporter.otlp.proto.http.trace_exporter", raising=False
    )
    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ImportError, match=r"cloudtracelog\[tracing\]"):
        setup_tracing(service_name="docs-service")
