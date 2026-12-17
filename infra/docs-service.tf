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
  dummy_base_image = "nginx:1.27.2"
  dummy_port       = "80"
  docs_service_roles = [
    "roles/aiplatform.user",
    "roles/discoveryengine.viewer",
    "roles/logging.logWriter",
    "roles/cloudtrace.agent",
    "roles/telemetry.tracesWriter",
  ]
  docs_sa_users = [
    "serviceAccount:${google_service_account.cloudbuild.email}"
  ]
  docs_service_invokers = concat(
    var.dev_principals,
    [
      "serviceAccount:service-${data.google_project.project.number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com"
    ]
  )
}

resource "google_service_account" "docs_service" {
  project      = data.google_project.project.project_id
  account_id   = "docs-service"
  display_name = "Documentation service"
}

resource "google_project_iam_member" "docs_service" {
  for_each = toset(local.docs_service_roles)
  project  = data.google_project.project.project_id
  role     = each.key
  member   = "serviceAccount:${google_service_account.docs_service.email}"
}

resource "google_service_account_iam_member" "docs_service_users" {
  for_each           = toset(local.docs_sa_users)
  service_account_id = google_service_account.docs_service.id
  role               = "roles/iam.serviceAccountUser"
  member             = each.key
}

resource "google_cloud_run_v2_service" "docs_service" {
  provider            = google-beta
  deletion_protection = false
  project             = data.google_project.project.project_id
  name                = "docs-service"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  iap_enabled         = false

  template {
    service_account = google_service_account.docs_service.email
    scaling {
      min_instance_count = 1
      max_instance_count = 1
    }
    timeout          = "3600s"
    session_affinity = false
    containers {
      image = local.dummy_base_image
      ports {
        name           = "http1"
        container_port = local.dummy_port
      }
      resources {
        limits = {
          cpu    = "1000m"
          memory = "2Gi"
        }
      }
      env {
        name  = "PRODUCT_DOCUMENTATION_SERVING_CONFIG"
        value = "${google_discovery_engine_search_engine.product_documentation.id}/servingConfigs/default_search"
      }
      env {
        name  = "CUSTOMER_DOCUMENTATION_SERVING_CONFIG"
        value = "${google_discovery_engine_search_engine.customer_documentation.id}/servingConfigs/default_search"
      }
      env {
        name  = "PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "LOG_LEVEL"
        value = "DEBUG"
      }
    }
  }
  lifecycle {
    ignore_changes = [
      client,
      client_version,
      template[0].containers[0].image,
      template[0].containers[0].ports
    ]
  }
}

resource "google_agent_registry_service" "docs_service" {
  provider     = google-beta
  project      = data.google_project.project.project_id
  location     = var.region
  service_id   = "docs-service"
  display_name = "Documentation MCP Server"
  description  = "The MCP server that exposes documentation related tools."

  interfaces {
    url              = "${google_cloud_run_v2_service.docs_service.uri}/mcp"
    protocol_binding = "JSONRPC"
  }

  mcp_server_spec {
    type    = "TOOL_SPEC"
    content = jsonencode({ tools = [] })
  }

  lifecycle {
    ignore_changes = [
      mcp_server_spec
    ]
  }
  depends_on = [google_project_service.project]
}

resource "google_cloud_run_v2_service_iam_member" "docs_service_invokers" {
  for_each   = toset(local.docs_service_invokers)
  project    = google_cloud_run_v2_service.docs_service.project
  location   = google_cloud_run_v2_service.docs_service.location
  name       = google_cloud_run_v2_service.docs_service.name
  role       = "roles/run.invoker"
  member     = each.key
  depends_on = [google_project_service.project]
}

resource "google_cloud_run_v2_service_iam_member" "docs_service_agent_invoker" {
  project  = google_cloud_run_v2_service.docs_service.project
  location = google_cloud_run_v2_service.docs_service.location
  name     = google_cloud_run_v2_service.docs_service.name
  role     = "roles/run.invoker"
  member   = local.docs_agent_principal
}

