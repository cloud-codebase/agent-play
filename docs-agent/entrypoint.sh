#!/bin/sh
set -e

if [ -n "$REASONING_ENGINE_ID" ]; then
  export GOOGLE_CLOUD_AGENT_ENGINE_ID="$REASONING_ENGINE_ID"
fi
if [ -n "$GOOGLE_CLOUD_LOCATION" ] && [ -z "$GOOGLE_CLOUD_AGENT_ENGINE_LOCATION" ]; then
  export GOOGLE_CLOUD_AGENT_ENGINE_LOCATION="$GOOGLE_CLOUD_LOCATION"
fi

exec uvicorn server:create_app \
  --factory \
  --host=0.0.0.0 \
  --port="${PORT:-8080}" \
  "$@"
