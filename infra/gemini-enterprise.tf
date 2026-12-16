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

resource "google_discovery_engine_data_store" "gemini_enterprise" {
  provider          = google-beta
  project           = data.google_project.project.project_id
  location          = var.multi_region
  data_store_id     = "gemini-enterprise-store"
  display_name      = "Gemini Enterprise Store"
  industry_vertical = "GENERIC"
  content_config    = "NO_CONTENT"
  solution_types    = ["SOLUTION_TYPE_SEARCH"]
  depends_on        = [google_project_service.project]
}

resource "google_discovery_engine_search_engine" "gemini_enterprise" {
  provider          = google-beta
  project           = data.google_project.project.project_id
  location          = var.multi_region
  collection_id     = "default_collection"
  engine_id         = "gemini-enterprise"
  display_name      = "Gemini Enterprise"
  industry_vertical = "GENERIC"
  app_type          = "APP_TYPE_INTRANET"
  data_store_ids    = [google_discovery_engine_data_store.gemini_enterprise.data_store_id]

  search_engine_config {
    search_tier                = "SEARCH_TIER_ENTERPRISE"
    search_add_ons             = ["SEARCH_ADD_ON_LLM"]
    required_subscription_tier = "SUBSCRIPTION_TIER_SEARCH_AND_ASSISTANT"
  }

  common_config {
    company_name = "CloudCodebase"
  }
}

resource "google_project_iam_member" "discovery_engine_aiplatform_user" {
  project    = data.google_project.project.project_id
  role       = "roles/aiplatform.user"
  member     = "serviceAccount:service-${data.google_project.project.number}@gcp-sa-discoveryengine.iam.gserviceaccount.com"
  depends_on = [google_discovery_engine_search_engine.gemini_enterprise]
}
