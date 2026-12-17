# cloudtracelog

Zero-boilerplate **Google Cloud Structured Logging** and optional **OpenTelemetry Cloud Trace** setup for Python services deployed to **Cloud Run**, **Google Kubernetes Engine (GKE)**, and **Vertex AI Agent Engine**—using 100% standard `logging.getLogger(__name__)`, automatic OpenTelemetry trace correlation, and async-safe `contextvars`.

---

## Why `cloudtracelog`?

When deploying Python services to Google Cloud container runtimes, Google Cloud recommends writing **single-line structured JSON to `stdout`** (collected out-of-process by the platform's built-in log agent) rather than making logging RPCs from inside the application process. `cloudtracelog` eliminates the repeated boilerplate across services by providing:

1. **Google Cloud special JSON fields** (`severity`, RFC 3339 `time`, `logging.googleapis.com/sourceLocation`, `logging.googleapis.com/labels`, single-line exception tracebacks for Cloud Error Reporting).
2. **Cloud Trace correlation via OpenTelemetry** (`logging.googleapis.com/trace`, `logging.googleapis.com/spanId`, `logging.googleapis.com/trace_sampled`) extracted automatically from `opentelemetry.trace.get_current_span()`.
3. **Optional OTLP Cloud Trace setup (`cloudtracelog[tracing]`)** exporting directly to Google Cloud's Telemetry API (`telemetry.googleapis.com/v1/traces`) with W3C `traceparent` + `X-Cloud-Trace-Context` propagation and ADC authentication.
4. **100% pure stdlib `logging` in application code**—zero custom logger wrappers. Pass one-off attributes with standard `extra={...}` or propagate request/session attributes across async call trees (`bind_context` / `log_context` / `session_id_var`).
5. **Dual local/cloud ergonomics**: readable single-line text with `(key=value)` extras locally, structured JSON on Google Cloud.

---

## Publishing to Artifact Registry (Cloud Build)

This package is hosted in the project's private Python Artifact Registry repository (`python`, provisioned in `../infra/build.tf`).

Submit the Cloud Build pipeline from this directory to build and publish `cloudtracelog` using `uv` and GCP Application Default Credentials (`keyring`):

```bash
PROJECT_ID="your-project-id"
REGION="europe-west4"

gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config="cloudbuild.yaml" \
  --service-account="projects/${PROJECT_ID}/serviceAccounts/cloudbuild@${PROJECT_ID}.iam.gserviceaccount.com" \
  --substitutions="\
_PYTHON_REPO_URL=https://${REGION}-python.pkg.dev/${PROJECT_ID}/python/,\
_SA_EMAIL=projects/${PROJECT_ID}/serviceAccounts/cloudbuild@${PROJECT_ID}.iam.gserviceaccount.com" \
  .
```

---

## Installation

### From the private Artifact Registry repository

One-time local setup so `uv` authenticates to Artifact Registry via `gcloud auth application-default login`:

```bash
uv tool install keyring --with keyrings.google-artifactregistry-auth
export UV_KEYRING_PROVIDER=subprocess
export UV_EXTRA_INDEX_URL="https://oauth2accesstoken@${REGION}-python.pkg.dev/${PROJECT_ID}/python/simple/"
```

Then declare the dependency in your service's `pyproject.toml`:

```toml
# Logging only (e.g. ADK agents where `otel_to_cloud=True` already configures tracing)
dependencies = ["cloudtracelog"]

# Logging + OpenTelemetry OTLP Cloud Trace setup (e.g. standalone Cloud Run / FastMCP services)
dependencies = ["cloudtracelog[tracing]"]
```

### Local editable override

When iterating on `cloudtracelog` locally before publishing a new version:

```bash
# Install editable override into the service's existing .venv
uv pip install -e "../cloudtracelog[tracing]"

# Or run a single command with the local editable copy
uv run --with-editable ../cloudtracelog python -m docs_service.main
```

---

## Quickstart

### Logging

Configure `cloudtracelog` once at startup—all other modules use standard `logging.getLogger(__name__)`:

```python
import logging
from cloudtracelog import setup_logging

# Auto-detects Google Cloud runtime (Cloud Run, GKE, Vertex AI Agent Engine) vs local dev,
# GOOGLE_CLOUD_PROJECT, LOG_LEVEL (default INFO), and LOG_FORMAT.
setup_logging()

logger = logging.getLogger(__name__)

# Single-call attributes via standard `extra={...}`
logger.info("Order processed", extra={"order_id": "ord-9001", "amount": 49.99})
```

- **Local console output (`STANDARD`):**

  ```text
  2026-11-20 15:30:00,123 - __main__ - INFO - Order processed (order_id=ord-9001, amount=49.99)
  ```

- **Google Cloud `stdout` output (`JSON`):**

  ```json
  {"severity": "INFO", "message": "Order processed", "logger": "__main__", "time": "2026-11-20T14:30:00.123456+00:00", "logging.googleapis.com/sourceLocation": {"file": "/app/main.py", "line": 11, "function": "<module>"}, "order_id": "ord-9001", "amount": 49.99, "logging.googleapis.com/trace": "projects/my-project/traces/4bf92f3577b34da6a3ce929d0e0e4736", "logging.googleapis.com/spanId": "00f067aa0ba902b7", "logging.googleapis.com/trace_sampled": true}
  ```

### OpenTelemetry Cloud Trace Setup (`cloudtracelog[tracing]`)

For standalone services that don't already have framework-managed tracing (such as FastMCP / Starlette / FastAPI services on Cloud Run), install `cloudtracelog[tracing]` and call `setup_tracing()`:

```python
from cloudtracelog import setup_logging, setup_tracing

setup_logging(
    project_id="my-project",
    app_loggers=["my_service", "__main__"],
)
setup_tracing(
    service_name="my-service",
    project_id="my-project",
    sample_rate=0.1,
)
```

What `setup_tracing()` configures:

- **Propagation:** `CompositePropagator` supporting both `X-Cloud-Trace-Context` (`CloudTraceFormatPropagator`) and W3C `traceparent` (`TraceContextTextMapPropagator`).
- **Sampling:** `ParentBased(TraceIdRatioBased(sample_rate))`, including sampling unsampled remote parents (e.g. Cloud Run's GFE header).
- **Export:** Native OTLP/HTTP (`OTLPSpanExporter`) to `https://telemetry.googleapis.com/v1/traces` authenticated via ADC (`google.auth.transport.requests.AuthorizedSession`) with `gcp.project_id` attached as a resource attribute.
- **Local safety:** `export_to_gcp` defaults to `is_gcp_environment()` (`True` on Cloud Run / GKE / Agent Engine, `False` locally to avoid GCP auth errors).

**GCP prerequisites for trace export:**

- API enabled: `telemetry.googleapis.com`
- Service account IAM role: `roles/telemetry.tracesWriter`

> **Note for ADK agents:** Agents using `google-adk[otel-gcp]` with `get_fast_api_app(..., otel_to_cloud=True)` already configure OpenTelemetry tracing automatically. They only need plain `cloudtracelog` (no `[tracing]` extra) and `setup_logging()`.

---

## Attaching Extra Attributes

### 1. Per-call attributes (stdlib `extra={...}`)

No `cloudtracelog` imports needed in your application modules:

```python
import logging

logger = logging.getLogger(__name__)

logger.info("Query finished", extra={"project_id": "sap-prod", "rows": 42})
logger.error("Upstream timeout", exc_info=True, extra={"endpoint": "/v1/search"})
```

### 2. Request / Session `contextvars` (`bind_context`, `log_context`, `session_id_var`)

Propagate attributes automatically across every function, library, and child `asyncio` task in the current request or agent invocation:

```python
from cloudtracelog import bind_context, log_context, register_context_var

# Imperative binding for the current request/task lifecycle
bind_context(session_id="sess-123", user_id="u-456")

# Or scoped override that restores previous values on exit
with log_context(tool_name="search_docs"):
    logger.info("Executing tool", extra={"query": "firewall rules"})

# Already have a ContextVar in your codebase? Register it once:
register_context_var("correlation_id", existing_correlation_id_var)
```

*(Explicit per-call `extra={...}` keys take precedence over ambient `contextvars` values.)*

---

## Vertex AI Agent Engine & Google ADK Example

Agent Engine sets `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=true` / `REASONING_ENGINE_ID` and manages OpenTelemetry spans per invocation. `cloudtracelog` correlates every agent and tool log with Cloud Trace and attaches the ADK `session.id`:

```python
import logging
from google.adk.agents.callback_context import CallbackContext
from cloudtracelog import session_id_var, setup_logging

setup_logging()
logger = logging.getLogger(__name__)


def before_agent_log_callback(callback_context: CallbackContext) -> None:
    if callback_context.session and callback_context.session.id:
        session_id_var.set(callback_context.session.id)
    logger.info("Agent %s starting", callback_context.agent_name)
```

---

## Isolating Application `DEBUG` Logs from Noisy Third-Party SDKs

Pass `app_loggers` to keep third-party libraries at `WARNING` on the root logger while enabling `DEBUG` (or `LOG_LEVEL`) for your own package namespaces:

```python
from cloudtracelog import setup_logging

setup_logging(
    project_id="my-project",
    log_format="JSON",
    log_level="DEBUG",
    app_loggers=["my_service", "my_shared_pkg"],
    static_fields={"service": "payments-worker"},
    labels={"env": "production"},
)
```

---

## Configuration & Environment Variables

When arguments to `setup_logging()` / `setup_tracing()` are omitted (`None`), `cloudtracelog` resolves them from environment variables:

| Parameter | Env Var Fallback | Default Behavior |
| :--- | :--- | :--- |
| `project_id` | `GOOGLE_CLOUD_PROJECT`, `GCP_PROJECT`, `GCLOUD_PROJECT`, `CLOUDSDK_CORE_PROJECT` (and ADC fallback in `setup_tracing`) | `None` (omits `logging.googleapis.com/trace` prefix if unset) |
| `log_format` | `LOG_FORMAT` (`JSON`, `STANDARD`, `TEXT`, `AUTO`) | `JSON` when running on Cloud Run / GKE / Agent Engine / Cloud Run Functions / App Engine; `STANDARD` locally |
| `log_level` | `LOG_LEVEL` | `INFO` |
| `export_to_gcp` (`setup_tracing`) | Detected via GCP runtime env vars (`K_SERVICE`, `REASONING_ENGINE_ID`, etc.) | `True` on Google Cloud runtimes, `False` locally |

---

## Development

This project uses [`uv`](https://docs.astral.sh/uv/) for dependency management, testing, linting, and building.

```bash
# Install dependencies (including dev group and tracing extra)
uv sync --dev --extra tracing

# Run unit tests with branch coverage
uv run pytest --cov=cloudtracelog

# Run Ruff linter & formatter checks
uv run ruff check .
uv run ruff format --check .

# Run strict Mypy type checking
uv run mypy

# Build wheel and sdist
uv build
```

## License

Licensed under the Apache License, Version 2.0.
