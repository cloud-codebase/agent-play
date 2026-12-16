# Agent Play — Multi-Agent Grounded Assistant on Vertex AI & Gemini Enterprise

Reference architecture for a multi-agent system on **Vertex AI Agent Engine** (`AGENT_IDENTITY`) integrated with **Gemini Enterprise**: an `orchestrator-agent` dynamically discovers A2A specialist agents (`docs-agent`) from **Agent Registry**, delegates tasks via **A2A** (`AgentTool`), and `docs-agent` queries an IAM-protected **stateless FastMCP server on Cloud Run** (`docs-service`) backed by **mixed Vertex AI Search (Discovery Engine) datastores** (public + document-ACL enforced).

## Components

```mermaid
flowchart LR
    GE["Gemini Enterprise (eu)"]
    ORCH["Orchestrator Agent<br/>(Agent Engine)"]
    DOCS["Docs Agent<br/>(Agent Engine)"]
    SVC["Docs Service<br/>(Cloud Run FastMCP)"]
    VS["Vertex AI Search<br/>(Product & Customer Datastores)"]
    AR["Agent Registry"]

    GE -->|"Agent Runtime"| ORCH
    ORCH -->|"A2A (HTTP+JSON)"| DOCS
    DOCS -->|"MCP (Stateless HTTP)"| SVC
    SVC -->|"Search API"| VS

    ORCH -. "discovers A2A agents" .-> AR
    DOCS -. "discovers MCP servers" .-> AR
```

- **[`infra/`](infra/)**: Terraform provisioning Vertex AI Search datastores, Gemini Enterprise app, Cloud Run (`docs-service`), Agent Registry service & 3LO binding, shared Agent Identity 3LO auth provider (`google-3lo-auth` in `auth.tf`), Reasoning Engines (`orchestrator-agent`, `docs-agent`), and IAM.
- **[`orchestrator-agent/`](orchestrator-agent/README.md)**: ADK orchestrator on Vertex AI Agent Engine (`europe-west4`) using Gemini (`eu`). Discovers allowlisted `A2A_AGENT`s from Agent Registry (`a2a_agents.py`), enriches their descriptions with A2A `skills`, wraps them as `AgentTool`s for parallel execution, and enforces fail-closed grounding.
- **[`docs-agent/`](docs-agent/README.md)**: ADK specialist agent on Vertex AI Agent Engine (`europe-west4`) serving both ADK Reasoning Engine and A2A v1.0/v0.3 HTTP+JSON endpoints (`server.py`, `agent_card.py`), resolving allowlisted MCP servers from Agent Registry (`mcp_tools.py`).
- **[`docs-service/`](docs-service/README.md)**: Stateless Cloud Run FastMCP server (`stateless_http=True`) exposing `query_product_docs` (public) and `query_customer_docs` (ACL-protected).

---

## End-to-End Auth Flow

```mermaid
sequenceDiagram
    actor User
    participant GE as Gemini Enterprise (eu)
    participant ORCH as orchestrator-agent (Agent Engine)
    participant DOCS as docs-agent (Agent Engine A2A)
    participant SVC as docs-service (Cloud Run MCP)
    participant VS as Vertex AI Search (eu)

    User->>GE: 1. Query orchestrator (completes GE 3LO OAuth on first use)
    GE->>ORCH: 2. Invoke Agent Runtime with state["temp:{auth_id}"] = user 3LO token
    Note over ORCH: 3. AgentTool copies temp:* into RemoteA2aAgent<br/>interceptor adds GCP IAM token + A2A metadata["temp:*"]
    ORCH->>DOCS: 4. POST /a2a/message:stream<br/>Authorization: Bearer {orchestrator_agent_identity}<br/>metadata: {"temp:{auth_id}": "{user_3lo_token}"}
    Note over DOCS: 5. _convert_a2a_request copies metadata["temp:*"] to state_delta<br/>_HybridGcpAuthProvider extracts token & fetches Cloud Run OIDC ID token
    DOCS->>SVC: 6. POST /mcp<br/>X-Serverless-Authorization: Bearer {docs_agent_oidc}<br/>Authorization: Bearer {user_3lo_token}
    alt query_product_docs (no ACL)
        SVC->>VS: 7a. Search product-documentation using Cloud Run SA
    else query_customer_docs (ACL enabled)
        SVC->>VS: 7b. Search customer-docs using user 3LO token (ACLs enforced)
    end
```

1. **User 3LO OAuth in Gemini Enterprise:** On first query, GE prompts the user using its Discovery Engine `Authorization` resource and caches/refreshes the user's OAuth token in Discovery Engine's vault.
2. **GE → `orchestrator-agent` (Agent Runtime):** GE authenticates transport with its service agent (`roles/aiplatform.user`) and injects the user's access token into `session.state["temp:<auth_id>"]`.
3. **`orchestrator-agent` → `docs-agent` (A2A over `aiplatform.googleapis.com`):**
   - `AgentTool` propagates non-internal `temp:*` keys into the nested `RemoteA2aAgent` context.
   - `a2a_agents.py`'s `RequestInterceptor` sets `Authorization: Bearer <orchestrator_agent_identity>` (`roles/aiplatform.user`) for Vertex AI IAM and places the user's `temp:*` token in A2A JSON `request_metadata` (because `aiplatform.googleapis.com` has no `X-Serverless-Authorization` header and consumes `Authorization` at the gateway).
   - *(For Cloud Run A2A agents on `*.run.app`, the interceptor automatically attaches `X-Serverless-Authorization: Bearer <oidc_id_token>` instead.)*
4. **`docs-agent` A2A Metadata Bridge (`server.py`):** `_convert_a2a_request` copies incoming `temp:*` keys (excluding `temp:_adk*`) from `request.metadata` into `AgentRunRequest.state_delta` (ephemeral; `VertexAiSessionService` never persists `temp:` keys).
5. **`docs-agent` → `docs-service` (MCP over Cloud Run):**
   - `_HybridGcpAuthProvider` reads `session.state["temp:*"]` (falling back to Agent Identity `google-3lo-auth` outside GE) and sends `Authorization: Bearer <user_3lo_token>`.
   - `mcp_tools.py` attaches `X-Serverless-Authorization: Bearer <docs_agent_oidc_id_token>` for Cloud Run IAM (`roles/run.invoker`).
6. **Mixed Datastore Routing (`docs-service`):**
   - `query_product_docs`: ignores `Authorization` and uses `docs-service`'s Cloud Run SA (`roles/discoveryengine.viewer`).
   - `query_customer_docs`: extracts `Authorization: Bearer <user_3lo_token>` and queries `customer-docs`, enforcing user IAM (`roles/discoveryengine.agentspaceUser`) and document-level group ACLs.

---

## Key Tweaks & Gotchas

- **Dual 3LO Vaults (GE `Authorization` vs. `google_agent_identity_auth_provider.google_3lo`):**
  - Gemini Enterprise maintains its own Discovery Engine token vault (`session.state["temp:<auth_id>"]`) and cannot reuse `google-3lo-auth`. `_HybridGcpAuthProvider` bridges both so GE doesn't hang silently on `adk_request_credential`.
  - Keep `google_agent_registry_binding.docs_service_3lo` → `google_3lo` in Terraform even for GE-only usage: `AgentRegistry.get_mcp_toolset()` reads that binding to know the MCP toolset requires auth (`auth_scheme`).
  - Do **not** add a 3LO binding between `orchestrator-agent` and `docs-agent` on Agent Engine—`Authorization` must stay reserved for `orchestrator-agent`'s IAM token.
- **Custom-Container (BYOC) A2A on Vertex AI Agent Engine:**
  - ADK's built-in `adk api_server --a2a` and `to_a2a()` only mount **JSON-RPC**, whereas Agent Engine's `/a2a/*` gateway requires **HTTP+JSON REST** (`create_rest_routes(path_prefix="/a2a")`) + card routes (`/a2a/card`, `/a2a/v1/card`) served by [`docs-agent/server.py`](docs-agent/server.py).
  - `deploy.py` must publish **both** `spec.agent_card` (with wire string `"protocolBinding": "HTTP+JSON"`, not `"HTTP_JSON"`) **and** `spec.class_methods` (`api_mode: "a2a_extension"`) or Vertex AI rejects `/a2a/message:stream` with `400 FAILED_PRECONDITION`.
  - Agent Engine auto-registers Reasoning Engines in Agent Registry—do not create manual `google_agent_registry_service` resources for them.
- **Unbound `AGENT_IDENTITY` Tokens (`GOOGLE_API_ENABLE_RUNTIME_BOUND_TOKEN=false` & `bind_id_token=False`):**
  - Multi-regional Gemini (`aiplatform.eu.rep.googleapis.com`) and standard Cloud Run URLs (`*.a.run.app`) do not expose `.mtls` endpoints, so `AGENT_IDENTITY` must issue unbound tokens (`GOOGLE_API_ENABLE_RUNTIME_BOUND_TOKEN = "false"` in Terraform; `bind_id_token=False` for Cloud Run OIDC ID tokens).
- **Stateless MCP on Cloud Run (`stateless_http=True`):**
  - Eliminates per-instance MCP session state, avoids `409 Conflict` warnings on `GET /mcp` SSE reconnects, and allows horizontal scaling without sticky sessions (`session_affinity = false`).
- **IAM & Telemetry Details:**
  - `effective_identity` returns `agents.global.org-...` without a scheme; GCP IAM `member` requires `principal://${...}`.
  - End-user groups get **`roles/discoveryengine.agentspaceUser`** (includes `servingConfigs.search` without `documents.get`/`list`, keeping ACLs enforced); `docs-service` SA gets **`roles/discoveryengine.viewer`**.
  - `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY = "true"` must be set in Terraform `spec.deployment_spec.env` (not just `Dockerfile`) so Agent Engine Console displays *"Telemetry collection enabled"*.
