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
  google_3lo_users = merge(
    { for p in var.dev_principals : p => p },
    {
      docs_agent         = local.docs_agent_principal
      orchestrator_agent = local.orchestrator_agent_principal
    },
    var.customer_reader_groups,
  )
}

resource "google_agent_identity_auth_provider" "google_3lo" {
  provider         = google-beta
  project          = data.google_project.project.project_id
  location         = var.region
  auth_provider_id = "google-3lo-auth"
  description      = "Shared 3LO Google OAuth provider for end-user delegated access across agents"
  allowed_scopes   = ["https://www.googleapis.com/auth/cloud-platform"]

  auth_provider_type_params {
    three_legged_oauth {
      client_id            = var.iap_client_id
      client_secret        = var.iap_client_secret
      authorization_url    = "https://accounts.google.com/o/oauth2/v2/auth"
      token_url            = "https://oauth2.googleapis.com/token"
      default_continue_uri = "https://vertexaisearch.cloud.google.com/oauth-redirect"
    }
  }
  depends_on = [google_project_service.project]
}

resource "google_agent_identity_auth_provider_iam_member" "google_3lo_users" {
  for_each         = local.google_3lo_users
  provider         = google-beta
  project          = google_agent_identity_auth_provider.google_3lo.project
  location         = google_agent_identity_auth_provider.google_3lo.location
  auth_provider_id = google_agent_identity_auth_provider.google_3lo.auth_provider_id
  role             = "roles/agentidentity.user"
  member           = each.value
}
