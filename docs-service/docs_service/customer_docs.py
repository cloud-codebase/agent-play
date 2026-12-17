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


from fastmcp.server.dependencies import get_http_headers
from google.oauth2.credentials import Credentials

from docs_service.config import config
from docs_service.docs_common import DocumentationQueryResponse, execute_search


def _extract_user_credentials() -> Credentials:
    headers = get_http_headers() or {}
    auth_header = headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return Credentials(token=token)
    raise RuntimeError("Missing end-user OAuth access token in 'Authorization' header.")


async def query_customer_docs(
    query: str = "", generate_summary: bool | None = False
) -> DocumentationQueryResponse:
    """
    Queries the customer documentation (such as customer invoices) using the end-user's identity for ACL enforcement.

    Args:
        query: The search query.
        generate_summary: Controls the search results summary generation. Disabled by default.

    Returns:
        The documentation query response.

    """
    user_credentials = _extract_user_credentials()
    return await execute_search(
        serving_config=config.customer_documentation_serving_config,
        query=query,
        generate_summary=generate_summary,
        credentials=user_credentials,
        search_type="customer_docs",
    )
