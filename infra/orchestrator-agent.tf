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
  agent_allowed_a2a_agents = [google_vertex_ai_reasoning_engine.docs_agent.display_name]
  orchestrator_agent_roles = [
    "roles/aiplatform.user",
    "roles/agentregistry.viewer",
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    "roles/serviceusage.serviceUsageConsumer",
  ]
  orchestrator_agent_principal = "principal://${google_vertex_ai_reasoning_engine.orchestrator_agent.spec[0].effective_identity}"
}

resource "google_vertex_ai_reasoning_engine" "orchestrator_agent" {
  provider     = google-beta
  project      = data.google_project.project.project_id
  region       = var.region
  display_name = "orchestrator-agent"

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
        name  = "ALLOWED_A2A_AGENTS"
        value = join(",", local.agent_allowed_a2a_agents)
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

  context_spec {
    memory_bank_config {
      generation_config {
        model = "projects/${data.google_project.project.project_id}/locations/${var.multi_region}/publishers/google/models/gemini-3.8-flash"
        generation_trigger_config {
          generation_rule {
            idle_duration       = "300s"
            overlap_event_count = 1
          }
        }
      }

      ttl_config {
        default_ttl = "7776000s" # 90 days
      }

      customization_configs {
        memory_topics {
          managed_memory_topic {
            managed_topic_enum = "USER_PERSONAL_INFO"
          }
        }
        memory_topics {
          managed_memory_topic {
            managed_topic_enum = "USER_PREFERENCES"
          }
        }
        memory_topics {
          managed_memory_topic {
            managed_topic_enum = "EXPLICIT_INSTRUCTIONS"
          }
        }
        memory_topics {
          custom_memory_topic {
            label       = "user_interest_areas"
            description = "User's role, projects, products, and recurring technical or business interest areas. Exclude customer invoice numbers, billing amounts, pricing, payment details, and confidential customer document contents."
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [
      spec[0].container_spec,
      spec[0].deployment_spec
    ]
  }
  depends_on = [google_project_service.project]
}

resource "google_project_iam_member" "orchestrator_agent" {
  for_each = toset(local.orchestrator_agent_roles)
  project  = data.google_project.project.project_id
  role     = each.key
  member   = local.orchestrator_agent_principal
}
