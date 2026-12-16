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

from functools import cache
from typing import Dict, List, Optional

from google.api_core.client_options import ClientOptions
from google.auth.credentials import Credentials
from google.cloud.discoveryengine_v1 import (
    SearchRequest,
    SearchServiceAsyncClient,
)
from pydantic import BaseModel, Field


class DocumentationQueryResponse(BaseModel):
    """Represents the documentation query response."""

    summary: Optional[str] = Field(
        default=None, description="The summary of search results."
    )

    class Document(BaseModel):
        uri: str = Field(description="Document URI.")
        title: str = Field(description="Document title.")
        relevance_score: Optional[float] = Field(
            default=None,
            description="Relevance score based on similarity to query.",
        )
        content: str = Field(description="The content of relevant document chunks.")
        metadata: Dict[str, str] = Field(
            default_factory=dict, description="The document metadata."
        )

    documents: List[Document] = Field(
        default_factory=list, description="The list of found documents."
    )


def _get_client_options(location: str = "eu") -> Optional[ClientOptions]:
    return (
        ClientOptions(api_endpoint=f"{location}-discoveryengine.googleapis.com")
        if location != "global"
        else None
    )


@cache
def _get_default_search_client(location: str = "eu") -> SearchServiceAsyncClient:
    return SearchServiceAsyncClient(client_options=_get_client_options(location))


def _create_search_client(
    location: str = "eu", credentials: Optional[Credentials] = None
) -> SearchServiceAsyncClient:
    if credentials is None:
        return _get_default_search_client(location)
    return SearchServiceAsyncClient(
        credentials=credentials,
        client_options=_get_client_options(location),
    )


def _extract_location(serving_config: str) -> str:
    parts = serving_config.split("/")
    return parts[parts.index("locations") + 1] if "locations" in parts else "global"


async def execute_search(
    serving_config: str,
    query: str = "",
    generate_summary: Optional[bool] = False,
    credentials: Optional[Credentials] = None,
) -> DocumentationQueryResponse:
    """Executes a Discovery Engine search request and formats chunk results."""
    request = SearchRequest(
        serving_config=serving_config,
        query=query,
        page_size=3,
        content_search_spec=SearchRequest.ContentSearchSpec(
            search_result_mode=SearchRequest.ContentSearchSpec.SearchResultMode.CHUNKS,
            chunk_spec=SearchRequest.ContentSearchSpec.ChunkSpec(
                num_previous_chunks=1,
                num_next_chunks=1,
            ),
            summary_spec=(
                SearchRequest.ContentSearchSpec.SummarySpec(
                    summary_result_count=3,
                    include_citations=True,
                    ignore_adversarial_query=True,
                    ignore_non_summary_seeking_query=False,
                    model_spec=SearchRequest.ContentSearchSpec.SummarySpec.ModelSpec(
                        version="stable",
                    ),
                )
                if generate_summary
                else None
            ),
        ),
    )
    serving_location = _extract_location(request.serving_config)
    try:
        client = _create_search_client(
            location=serving_location, credentials=credentials
        )
        response = await client.search(request)
        documents = []
        for item in response.results:
            chunk = item.chunk
            doc_meta = chunk.document_metadata
            prev_texts = [
                c.content for c in reversed(chunk.chunk_metadata.previous_chunks)
            ]
            next_texts = [c.content for c in chunk.chunk_metadata.next_chunks]
            documents.append(
                DocumentationQueryResponse.Document(
                    uri=doc_meta.uri,
                    title=doc_meta.title,
                    relevance_score=(
                        chunk.relevance_score or item.rank_signals.relevance_score
                    ),
                    content="\n\n".join([*prev_texts, chunk.content, *next_texts]),
                    metadata=(
                        {k: str(v) for k, v in doc_meta.struct_data.items()}
                        if doc_meta.struct_data
                        else {}
                    ),
                )
            )
        return DocumentationQueryResponse(
            summary=response.summary.summary_text or None,
            documents=documents,
        )
    except Exception as e:
        raise RuntimeError(f"Search error: {e}") from e
