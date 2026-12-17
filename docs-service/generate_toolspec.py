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

"""Generates an Agent Registry MCP toolspec JSON from the FastMCP server."""

import asyncio
import json
import sys

from docs_service.mcp_server import mcp

ALLOWED_KEYS = {"name", "description", "inputSchema", "annotations"}


async def build_toolspec() -> str:
    tools = await mcp.get_tools()
    tool_list = []
    for tool in tools.values():
        raw = tool.to_mcp_tool().model_dump(exclude_none=True)
        tool_list.append({k: v for k, v in raw.items() if k in ALLOWED_KEYS})
    return json.dumps({"tools": tool_list}, indent=2) + "\n"


if __name__ == "__main__":
    output = asyncio.run(build_toolspec())
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as f:
            f.write(output)
    else:
        sys.stdout.write(output)
