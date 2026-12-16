/**
 * Copyright 2026 Google LLC
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

locals {
  agent_allowed_mcp_servers = [google_agent_registry_service.docs_service.service_id]
  docs_agent_roles = [
    "roles/aiplatform.user",
    "roles/agentregistry.viewer",
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    "roles/serviceusage.serviceUsageConsumer",
  ]
  docs_agent_principal = "principal://${google_vertex_ai_reasoning_engine.docs_agent.spec[0].effective_identity}"
  docs_agent_short_id  = regex("[^/]+$", google_vertex_ai_reasoning_engine.docs_agent.id)
  docs_agent_urn       = "urn:agent:projects-${data.google_project.project.number}:projects:${data.google_project.project.number}:locations:${var.region}:aiplatform:reasoningEngines:${local.docs_agent_short_id}"
  docs_service_urn     = "urn:mcp:projects-${data.google_project.project.number}:projects:${data.google_project.project.number}:locations:${var.region}:agentregistry:services:${google_agent_registry_service.docs_service.service_id}"
}

resource "google_vertex_ai_reasoning_engine" "docs_agent" {
  provider     = google-beta
  project      = data.google_project.project.project_id
  region       = var.region
  display_name = "docs-agent"

  spec {
    identity_type   = "AGENT_IDENTITY"
    agent_framework = "google-adk"

    deployment_spec {
      env {
        name  = "GOOGLE_CLOUD_LOCATION"
        value = var.region
      }
      env {
        name  = "GENAI_MODEL_LOCATION"
        value = var.multi_region
      }
      env {
        name  = "ALLOWED_MCP_SERVERS"
        value = join(",", local.agent_allowed_mcp_servers)
      }
      # Multi-regional Gemini endpoints (aiplatform.eu.rep.googleapis.com) do not expose
      # an .mtls.googleapis.com endpoint, so AGENT_IDENTITY must issue unbound tokens.
      env {
        name  = "GOOGLE_API_ENABLE_RUNTIME_BOUND_TOKEN"
        value = "false"
      }
      env {
        name  = "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"
        value = "true"
      }
    }

    container_spec {
      image_uri = var.agent_dummy_image_uri
      port      = var.agent_dummy_image_port
    }
  }

  lifecycle {
    ignore_changes = [
      spec[0].agent_card,
      spec[0].class_methods,
      spec[0].container_spec,
      spec[0].deployment_spec
    ]
  }
  depends_on = [google_project_service.project]
}

resource "google_project_iam_member" "docs_agent" {
  for_each = toset(local.docs_agent_roles)
  project  = data.google_project.project.project_id
  role     = each.key
  member   = local.docs_agent_principal
}

resource "google_agent_registry_binding" "docs_service_3lo" {
  provider     = google-beta
  project      = data.google_project.project.project_id
  location     = var.region
  binding_id   = "docs-service-3lo"
  display_name = "Docs Agent to Docs Service 3LO Binding"
  description  = "Binds docs-agent to docs-service MCP server with 3LO end-user credentials"

  source {
    identifier = local.docs_agent_urn
  }

  target {
    identifier = local.docs_service_urn
  }

  auth_provider_binding {
    auth_provider = google_agent_identity_auth_provider.google_3lo.name
    scopes        = ["https://www.googleapis.com/auth/cloud-platform"]
  }
  depends_on = [google_project_service.project]
}
