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


from docs_service.config import config
from docs_service.docs_common import DocumentationQueryResponse, execute_search


async def query_product_docs(
    query: str = "", generate_summary: bool | None = False
) -> DocumentationQueryResponse:
    """
    Queries the product documentation.

    Args:
        query: The search query.
        generate_summary: Controls the search results summary generation. Disabled by default.

    Returns:
        The documentation query response.

    """
    return await execute_search(
        serving_config=config.product_documentation_serving_config,
        query=query,
        generate_summary=generate_summary,
        search_type="product_docs",
    )
