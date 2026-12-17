# syntax=docker/dockerfile:1

ARG PYTHON_VERSION=3.14
ARG BASE_LAYER=slim-bookworm

# ==============================================================================
# Stage 1: Builder
# ==============================================================================
FROM python:${PYTHON_VERSION}-${BASE_LAYER} AS builder

# Copy uv binaries from the official Astral image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# - UV_COMPILE_BYTECODE=1: Compile .py to .pyc for faster startup times
# - UV_PYTHON_DOWNLOADS=0: Use the base image's system Python interpreter
# - UV_KEYRING_PROVIDER=subprocess: Authenticate to Artifact Registry via GCP ADC
ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=0 \
    UV_KEYRING_PROVIDER=subprocess \
    PATH="/root/.local/bin:$PATH"

RUN uv tool install keyring --with keyrings.google-artifactregistry-auth

WORKDIR /app

# 1. Install third-party dependencies first for optimal layer caching.
#    This layer only rebuilds when pyproject.toml changes.
ARG UV_EXTRA_INDEX_URL
COPY pyproject.toml ./
RUN if [ -n "$UV_EXTRA_INDEX_URL" ]; then \
        REPO="${UV_EXTRA_INDEX_URL#https://}"; \
        REPO="${REPO#oauth2accesstoken@}"; \
        REPO="${REPO%/}"; \
        REPO="${REPO%/simple}"; \
        export UV_EXTRA_INDEX_URL="https://oauth2accesstoken@${REPO}/simple/"; \
    fi \
    && uv sync --no-install-project --no-dev --no-cache

# 2. Copy the application source code.
COPY . /app

# ==============================================================================
# Stage 2: Runtime
# ==============================================================================
FROM python:${PYTHON_VERSION}-${BASE_LAYER} AS runtime

# Create a non-root user and group with no login shell
RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --shell /usr/sbin/nologin --no-create-home appuser

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    PORT=8080 \
    GOOGLE_GENAI_USE_ENTERPRISE="true" \
    OTEL_SEMCONV_STABILITY_OPT_IN="gen_ai_latest_experimental" \
    OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT="EVENT_ONLY"

WORKDIR /app

# Copy the application and virtual environment from the builder stage
COPY --from=builder --chown=appuser:appuser /app /app
RUN chmod +x /app/entrypoint.sh

USER appuser

EXPOSE 8080

ENTRYPOINT ["/app/entrypoint.sh"]
