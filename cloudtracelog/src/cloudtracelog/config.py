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

"""Logging setup, dictConfig builder, and Google Cloud runtime auto-detection."""

from __future__ import annotations

import logging
import logging.config
import os
from collections.abc import Iterable, Mapping
from typing import Any

from .context import ContextFilter
from .formatters import GCP_LOG_LEVELS_MAPPING, GoogleCloudJSONFormatter, StandardExtraFormatter

DEFAULT_STANDARD_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

_GCP_PROJECT_ENV_VARS: tuple[str, ...] = (
    "GOOGLE_CLOUD_PROJECT",
    "GCP_PROJECT",
    "GCLOUD_PROJECT",
    "CLOUDSDK_CORE_PROJECT",
)

_GCP_RUNTIME_ENV_VARS: tuple[str, ...] = (
    "K_SERVICE",  # Cloud Run Service
    "CLOUD_RUN_JOB",  # Cloud Run Job
    "KUBERNETES_SERVICE_HOST",  # Google Kubernetes Engine (GKE)
    "REASONING_ENGINE_ID",  # Vertex AI Agent Engine
    "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY",  # Vertex AI Agent Engine telemetry
    "FUNCTION_TARGET",  # Cloud Run Functions (2nd gen)
    "GAE_SERVICE",  # App Engine
)

DEFAULT_QUIET_LOGGERS: dict[str, str] = {
    "google_genai.models": "ERROR",
    "httpcore": "WARNING",
    "httpx": "WARNING",
    "urllib3": "WARNING",
}

DEFAULT_UVICORN_LOGGERS: dict[str, str] = {
    "uvicorn": "INFO",
    "uvicorn.error": "INFO",
    "uvicorn.access": "INFO",
}


def detect_gcp_project() -> str | None:
    """Detect the Google Cloud project ID from standard environment variables."""
    for env_var in _GCP_PROJECT_ENV_VARS:
        value = os.getenv(env_var, "").strip()
        if value:
            return value
    return None


def is_gcp_environment() -> bool:
    """Return ``True`` when running inside Cloud Run, GKE, Vertex AI Agent Engine, etc."""
    return any(bool(os.getenv(var, "").strip()) for var in _GCP_RUNTIME_ENV_VARS)


def _resolve_log_level(log_level: str | None) -> str:
    raw = (log_level if log_level is not None else os.getenv("LOG_LEVEL", "INFO")).strip().upper()
    if raw in GCP_LOG_LEVELS_MAPPING and raw != "NOTSET":
        return "WARNING" if raw == "WARN" else ("CRITICAL" if raw == "FATAL" else raw)
    return "INFO"


def _resolve_use_json(log_format: str | None) -> bool:
    raw = (log_format if log_format is not None else os.getenv("LOG_FORMAT", "")).strip().upper()
    if raw == "JSON":
        return True
    if raw in {"STANDARD", "TEXT", "CONSOLE", "PLAIN"}:
        return False
    # Empty or "AUTO": emit JSON automatically on Google Cloud runtimes, readable text locally
    return is_gcp_environment()


def build_logging_config(
    project_id: str | None = None,
    log_format: str | None = None,
    log_level: str | None = None,
    *,
    app_loggers: Iterable[str] | None = None,
    root_level: str | None = None,
    logger_levels: Mapping[str, str] | None = None,
    static_fields: Mapping[str, Any] | None = None,
    labels: Mapping[str, str] | None = None,
    include_source_location: bool = True,
    error_reporting_type: bool = False,
    standard_format: str = DEFAULT_STANDARD_FORMAT,
    stream: str = "ext://sys.stdout",
    quiet_noisy_loggers: bool = True,
) -> dict[str, Any]:
    """Build a ``logging.config.dictConfig`` dictionary without applying it."""
    resolved_project = (project_id.strip() if project_id else None) or detect_gcp_project()
    resolved_level = _resolve_log_level(log_level)
    use_json = _resolve_use_json(log_format)

    app_logger_list = [name for name in (app_loggers or ()) if name]
    if root_level is not None:
        resolved_root_level = _resolve_log_level(root_level)
    elif app_logger_list:
        resolved_root_level = "WARNING"
    else:
        resolved_root_level = resolved_level

    loggers_cfg: dict[str, Any] = {
        "": {
            "handlers": ["console"],
            "level": resolved_root_level,
        },
    }

    for name, lvl in DEFAULT_UVICORN_LOGGERS.items():
        loggers_cfg[name] = {
            "handlers": ["console"],
            "level": lvl,
            "propagate": False,
        }

    if quiet_noisy_loggers:
        for name, lvl in DEFAULT_QUIET_LOGGERS.items():
            loggers_cfg[name] = {
                "handlers": ["console"],
                "level": lvl,
                "propagate": False,
            }

    for app_logger in app_logger_list:
        loggers_cfg[app_logger] = {
            "handlers": ["console"],
            "level": "DEBUG",
            "propagate": False,
        }

    if logger_levels:
        for name, lvl in logger_levels.items():
            normalized_lvl = _resolve_log_level(lvl)
            if name == "":
                loggers_cfg[""]["level"] = normalized_lvl
            else:
                loggers_cfg[name] = {
                    "handlers": ["console"],
                    "level": normalized_lvl,
                    "propagate": False,
                }

    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "context_filter": {
                "()": ContextFilter,
                "static_fields": dict(static_fields) if static_fields else None,
            },
        },
        "formatters": {
            "json": {
                "()": GoogleCloudJSONFormatter,
                "project_id": resolved_project,
                "static_fields": dict(static_fields) if static_fields else None,
                "labels": dict(labels) if labels else None,
                "include_source_location": include_source_location,
                "error_reporting_type": error_reporting_type,
            },
            "standard": {
                "()": StandardExtraFormatter,
                "fmt": standard_format,
            },
        },
        "handlers": {
            "console": {
                "level": resolved_level,
                "class": "logging.StreamHandler",
                "formatter": "json" if use_json else "standard",
                "filters": ["context_filter"],
                "stream": stream,
            },
        },
        "loggers": loggers_cfg,
    }


def setup_logging(
    project_id: str | None = None,
    log_format: str | None = None,
    log_level: str | None = None,
    *,
    app_loggers: Iterable[str] | None = None,
    root_level: str | None = None,
    logger_levels: Mapping[str, str] | None = None,
    static_fields: Mapping[str, Any] | None = None,
    labels: Mapping[str, str] | None = None,
    include_source_location: bool = True,
    error_reporting_type: bool = False,
    standard_format: str = DEFAULT_STANDARD_FORMAT,
    stream: str = "ext://sys.stdout",
    quiet_noisy_loggers: bool = True,
) -> dict[str, Any]:
    """Configure Python standard ``logging`` for Google Cloud or local development.

    Args:
        project_id: Google Cloud Project ID used to format ``logging.googleapis.com/trace``.
            Auto-detected from ``GOOGLE_CLOUD_PROJECT`` / ``GCP_PROJECT`` when omitted.
        log_format: ``"JSON"``, ``"STANDARD"`` (alias ``"TEXT"``), or ``None``/``"AUTO"``.
            Reads ``LOG_FORMAT`` env var when omitted, defaulting to ``"JSON"`` on
            Cloud Run / GKE / Vertex AI Agent Engine and ``"STANDARD"`` locally.
        log_level: Minimum log level (``"DEBUG"``, ``"INFO"``, ``"WARNING"``, ``"ERROR"``,
            ``"CRITICAL"``). Reads ``LOG_LEVEL`` env var when omitted (default ``"INFO"``).
        app_loggers: Optional package logger names (e.g. ``["my_service"]``). When set,
            root logger defaults to ``WARNING`` so third-party libraries stay quiet while
            your application loggers respect ``log_level``.
        root_level: Explicit level override for the root logger ``""``.
        logger_levels: Per-logger level overrides (e.g. ``{"uvicorn.access": "WARNING"}``).
        static_fields: Constant key-value attributes added to every emitted log entry.
        labels: Constant string labels added under ``logging.googleapis.com/labels`` in JSON mode.
        include_source_location: Include ``logging.googleapis.com/sourceLocation`` in JSON logs.
        error_reporting_type: Add ``@type`` for Cloud Error Reporting on exception logs.
        standard_format: Format string used by :class:`StandardExtraFormatter`.
        stream: Target stream URI for ``StreamHandler`` (default ``"ext://sys.stdout"``).
        quiet_noisy_loggers: Silence chatty HTTP/SDK loggers (``httpx``, ``urllib3``, etc.)
            to ``WARNING``/``ERROR`` by default.

    Returns:
        The dictionary configuration passed to ``logging.config.dictConfig``.
    """
    config_dict = build_logging_config(
        project_id=project_id,
        log_format=log_format,
        log_level=log_level,
        app_loggers=app_loggers,
        root_level=root_level,
        logger_levels=logger_levels,
        static_fields=static_fields,
        labels=labels,
        include_source_location=include_source_location,
        error_reporting_type=error_reporting_type,
        standard_format=standard_format,
        stream=stream,
        quiet_noisy_loggers=quiet_noisy_loggers,
    )
    logging.config.dictConfig(config_dict)
    return config_dict


# Backwards-compatible alias matching original setup_logging.py
logging_setup = setup_logging
