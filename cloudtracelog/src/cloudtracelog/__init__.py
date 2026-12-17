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

"""cloudtracelog: Google Cloud structured logging with Cloud Trace & context attributes."""

from .config import (
    build_logging_config,
    detect_gcp_project,
    is_gcp_environment,
    logging_setup,
    setup_logging,
)
from .context import (
    ContextFilter,
    bind_context,
    clear_context,
    get_context,
    log_context,
    register_context_var,
    session_id_var,
    set_session_id,
    unbind_context,
    unregister_context_var,
)
from .formatters import (
    ERROR_REPORTING_EVENT_TYPE,
    GCP_LOG_LEVELS_MAPPING,
    RESERVED_ATTRS,
    GoogleCloudJSONFormatter,
    StandardExtraFormatter,
)
from .tracing import setup_tracing

__version__ = "0.1.0"

__all__ = [
    "ERROR_REPORTING_EVENT_TYPE",
    "GCP_LOG_LEVELS_MAPPING",
    "RESERVED_ATTRS",
    "ContextFilter",
    "GoogleCloudJSONFormatter",
    "StandardExtraFormatter",
    "__version__",
    "bind_context",
    "build_logging_config",
    "clear_context",
    "detect_gcp_project",
    "get_context",
    "is_gcp_environment",
    "log_context",
    "logging_setup",
    "register_context_var",
    "session_id_var",
    "set_session_id",
    "setup_logging",
    "setup_tracing",
    "unbind_context",
    "unregister_context_var",
]
