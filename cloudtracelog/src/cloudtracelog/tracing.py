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

"""OpenTelemetry tracing setup for Google Cloud Trace via OTLP."""

from __future__ import annotations

from typing import TYPE_CHECKING

from opentelemetry import trace
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from .config import detect_gcp_project, is_gcp_environment

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import TracerProvider

GCP_OTLP_TRACES_ENDPOINT = "https://telemetry.googleapis.com/v1/traces"


def setup_tracing(
    service_name: str,
    *,
    project_id: str | None = None,
    sample_rate: float = 0.1,
    export_to_gcp: bool | None = None,
    endpoint: str = GCP_OTLP_TRACES_ENDPOINT,
) -> TracerProvider:
    """Configure global OpenTelemetry tracing for Google Cloud Trace via OTLP.

    Exports spans to Google Cloud's Telemetry API (``telemetry.googleapis.com``)
    authenticated with Application Default Credentials (ADC). Requires the
    ``roles/telemetry.tracesWriter`` IAM role and ``telemetry.googleapis.com`` API.

    Requires the optional ``tracing`` extra::

        pip install "cloudtracelog[tracing]"

    Args:
        service_name: Logical service name attached to the OTel ``service.name`` resource.
        project_id: Google Cloud Project ID attached as ``gcp.project_id`` resource
            attribute for Cloud Trace routing. Auto-detected from standard GCP
            environment variables or ADC when omitted.
        sample_rate: Root sampling ratio between ``0.0`` and ``1.0`` (honors parent
            sampling decisions; also applies to unsampled remote parents such as Cloud
            Run's GFE header).
        export_to_gcp: When ``True``, exports spans to Google Cloud Trace via OTLP
            ``BatchSpanProcessor``. Defaults to :func:`is_gcp_environment` so spans
            export on Cloud Run / GKE / Agent Engine without causing local auth errors.
        endpoint: OTLP HTTP traces endpoint (defaults to ``telemetry.googleapis.com``).

    Returns:
        The configured :class:`opentelemetry.sdk.trace.TracerProvider`.
    """
    try:
        import google.auth  # type: ignore[import-not-found]
        from google.auth.transport.requests import (  # type: ignore[import-not-found]
            AuthorizedSession,
        )
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-not-found]
            OTLPSpanExporter,
        )
        from opentelemetry.propagators.cloud_trace_propagator import (  # type: ignore[import-not-found]
            CloudTraceFormatPropagator,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
    except ImportError as exc:
        raise ImportError(
            "OpenTelemetry GCP tracing dependencies are not installed. "
            'Install them with: pip install "cloudtracelog[tracing]"'
        ) from exc

    resolved_project = (project_id.strip() if project_id else None) or detect_gcp_project()
    should_export = is_gcp_environment() if export_to_gcp is None else export_to_gcp

    credentials = None
    if should_export:
        credentials, adc_project = google.auth.default()
        if not resolved_project and isinstance(adc_project, str) and adc_project.strip():
            resolved_project = adc_project.strip()

    set_global_textmap(
        CompositePropagator(
            [
                CloudTraceFormatPropagator(),
                TraceContextTextMapPropagator(),
            ]
        )
    )

    resource_attrs: dict[str, str] = {"service.name": service_name}
    if resolved_project:
        resource_attrs["gcp.project_id"] = resolved_project

    ratio_sampler = TraceIdRatioBased(sample_rate)
    sampler = ParentBased(
        root=ratio_sampler,
        remote_parent_not_sampled=ratio_sampler,
    )
    provider = TracerProvider(
        resource=Resource.create(resource_attrs),
        sampler=sampler,
    )

    if should_export:
        exporter = OTLPSpanExporter(
            endpoint=endpoint,
            session=AuthorizedSession(credentials),
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))

    if not isinstance(trace.get_tracer_provider(), TracerProvider):
        trace.set_tracer_provider(provider)
    return provider
