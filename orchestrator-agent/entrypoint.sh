#!/bin/sh
set -e

EXTRA_ARGS=""

if [ -n "$REASONING_ENGINE_ID" ]; then
  export GOOGLE_CLOUD_AGENT_ENGINE_ID="$REASONING_ENGINE_ID"
fi
if [ -n "$GOOGLE_CLOUD_LOCATION" ] && [ -z "$GOOGLE_CLOUD_AGENT_ENGINE_LOCATION" ]; then
  export GOOGLE_CLOUD_AGENT_ENGINE_LOCATION="$GOOGLE_CLOUD_LOCATION"
fi
if [ -n "$SESSION_SERVICE_URI" ]; then
  EXTRA_ARGS="$EXTRA_ARGS --session_service_uri=${SESSION_SERVICE_URI}"
fi
if [ -n "$MEMORY_SERVICE_URI" ]; then
  EXTRA_ARGS="$EXTRA_ARGS --memory_service_uri=${MEMORY_SERVICE_URI}"
fi

exec adk api_server \
  --host=0.0.0.0 \
  --port="${PORT:-8080}" \
  --otel_to_cloud \
  --a2a \
  --gemini_enterprise_app_name=orchestrator_agent \
  $EXTRA_ARGS \
  "/app" \
  "$@"
