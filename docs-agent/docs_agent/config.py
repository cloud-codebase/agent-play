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

from dataclasses import dataclass
from os import environ, getenv


@dataclass
class Config:
    project_id: str
    location: str
    genai_model_location: str
    allowed_mcp_servers: list[str]
    oauth_continue_uri: str | None


def load_config() -> Config:
    raw_servers = getenv("ALLOWED_MCP_SERVERS", "docs-service")
    allowed_mcp_servers = [s.strip() for s in raw_servers.split(",") if s.strip()]
    return Config(
        project_id=environ["GOOGLE_CLOUD_PROJECT"],
        location=environ["GOOGLE_CLOUD_LOCATION"],
        genai_model_location=environ["GENAI_MODEL_LOCATION"],
        allowed_mcp_servers=allowed_mcp_servers,
        oauth_continue_uri=getenv("OAUTH_CONTINUE_URI"),
    )


config = load_config()
