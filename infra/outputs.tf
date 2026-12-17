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

output "product_documentation_bucket_name" {
  value = google_storage_bucket.product_documentation.name
}

output "customer_documentation_bucket_name" {
  value = google_storage_bucket.customer_documentation.name
}

output "docs_agent_reasoning_engine_id" {
  description = "Full resource ID of the docs-agent Vertex AI Reasoning Engine"
  value       = google_vertex_ai_reasoning_engine.docs_agent.id
}

output "docs_agent_effective_identity" {
  description = "SPIFFE Agent Identity principal assigned to docs-agent"
  value       = local.docs_agent_principal
}

output "google_3lo_oauth_redirect_url" {
  description = "System-generated OAuth 2.0 callback URL to register in your Google OAuth Web Client's Authorized Redirect URIs"
  value       = google_agent_identity_auth_provider.google_3lo.auth_provider_type_params[0].three_legged_oauth[0].redirect_url
}

output "gemini_enterprise_engine_id" {
  description = "Engine ID of the Gemini Enterprise intranet application"
  value       = google_discovery_engine_search_engine.gemini_enterprise.engine_id
}

output "orchestrator_agent_reasoning_engine_id" {
  description = "Full resource ID of the orchestrator-agent Vertex AI Reasoning Engine"
  value       = google_vertex_ai_reasoning_engine.orchestrator_agent.id
}

output "orchestrator_agent_effective_identity" {
  description = "SPIFFE Agent Identity principal assigned to orchestrator-agent"
  value       = local.orchestrator_agent_principal
}

output "python_artifact_repo_url" {
  description = "Private Python Artifact Registry Simple Index URL (for uv with keyring)"
  value       = "https://oauth2accesstoken@${google_artifact_registry_repository.python.location}-python.pkg.dev/${data.google_project.project.project_id}/${google_artifact_registry_repository.python.repository_id}/simple/"
}
