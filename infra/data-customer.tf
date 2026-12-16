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
  customer_documentation_collection_id      = "default_collection"
  customer_documentation_metadata_file_path = "data.jsonl"
}

# Grants Gemini Enterprise access and discoveryengine.servingConfigs.search (without
# raw documents.get/list) so document-level ACLs remain strictly enforced.
resource "google_project_iam_member" "customer_readers" {
  for_each = var.customer_reader_groups
  project  = data.google_project.project.project_id
  role     = "roles/discoveryengine.agentspaceUser"
  member   = each.value
}

resource "google_storage_bucket" "customer_documentation" {
  name                        = "${data.google_project.project.project_id}-customer-docs"
  location                    = var.multi_region
  uniform_bucket_level_access = true
  depends_on                  = [google_project_service.project]
}

resource "google_discovery_engine_data_store" "customer_documentation" {
  project           = data.google_project.project.project_id
  location          = var.multi_region
  data_store_id     = "customer-docs"
  display_name      = "Customer documentation"
  industry_vertical = "GENERIC"
  content_config    = "CONTENT_REQUIRED"
  solution_types    = ["SOLUTION_TYPE_SEARCH"]
  acl_enabled       = true
  depends_on        = [google_project_service.project]

  document_processing_config {
    chunking_config {
      layout_based_chunking_config {
        chunk_size                = 500
        include_ancestor_headings = true
      }
    }
    default_parsing_config {
      layout_parsing_config {
        enable_table_annotation = true
        enable_image_annotation = true
      }
    }
  }
}

resource "google_discovery_engine_search_engine" "customer_documentation" {
  project           = data.google_project.project.project_id
  location          = var.multi_region
  collection_id     = local.customer_documentation_collection_id
  engine_id         = "customer-docs"
  display_name      = "Customer Documentation"
  data_store_ids    = [google_discovery_engine_data_store.customer_documentation.data_store_id]
  industry_vertical = "GENERIC"

  search_engine_config {
    search_tier    = "SEARCH_TIER_ENTERPRISE"
    search_add_ons = ["SEARCH_ADD_ON_LLM"]
  }
  common_config {
    company_name = "CloudCodebase"
  }
}

resource "google_cloud_scheduler_job" "customer_documentation_refresh" {
  project     = data.google_project.project.project_id
  region      = var.region
  name        = "customer-documentation-refresh"
  description = "Triggers periodic ingestion of customer documentation from Cloud Storage to Discovery Engine datastore"
  schedule    = "0 1 * * *" # Runs daily at 1am
  time_zone   = "Etc/UTC"

  http_target {
    http_method = "POST"
    uri         = "https://${var.multi_region == "global" ? "" : "${var.multi_region}-"}discoveryengine.googleapis.com/v1/projects/${data.google_project.project.project_id}/locations/${var.multi_region}/collections/${local.customer_documentation_collection_id}/dataStores/${google_discovery_engine_data_store.customer_documentation.data_store_id}/branches/default_branch/documents:import"

    headers = {
      "Content-Type" = "application/json"
    }

    body = base64encode(jsonencode({
      gcsSource = {
        inputUris  = ["gs://${google_storage_bucket.customer_documentation.name}/${local.customer_documentation_metadata_file_path}"]
        dataSchema = "document"
      }
      reconciliationMode = "FULL"
    }))

    oauth_token {
      service_account_email = google_service_account.datastore_syncer.email
    }
  }
  depends_on = [google_project_service.project]
}
