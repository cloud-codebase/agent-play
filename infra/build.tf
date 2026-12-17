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
  cloud_build_roles = [
    "roles/storage.objectAdmin",
    "roles/logging.logWriter",
    "roles/run.developer",
    "roles/serviceusage.serviceUsageConsumer",
    "roles/agentregistry.editor",
    "roles/aiplatform.user",
  ]
  repository_readers = [
    "serviceAccount:service-${data.google_project.project.number}@serverless-robot-prod.iam.gserviceaccount.com",
    "serviceAccount:service-${data.google_project.project.number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com"
  ]
  repository_writers = [
    "serviceAccount:${google_service_account.cloudbuild.email}"
  ]
}

resource "google_service_account" "cloudbuild" {
  project      = data.google_project.project.project_id
  account_id   = "cloudbuild"
  display_name = "Cloudbuild service account"
}

resource "google_project_iam_member" "cloudbuild" {
  for_each = toset(local.cloud_build_roles)
  project  = data.google_project.project.project_id
  role     = each.key
  member   = "serviceAccount:${google_service_account.cloudbuild.email}"
}

resource "google_artifact_registry_repository" "containers" {
  project       = data.google_project.project.project_id
  location      = var.region
  repository_id = "containers"
  description   = "Container repository"
  format        = "DOCKER"
  depends_on    = [google_project_service.project]
}

resource "google_artifact_registry_repository_iam_member" "containers_writers" {
  for_each   = toset(local.repository_writers)
  project    = data.google_project.project.project_id
  location   = google_artifact_registry_repository.containers.location
  repository = google_artifact_registry_repository.containers.name
  role       = "roles/artifactregistry.writer"
  member     = each.key
}

resource "google_artifact_registry_repository_iam_member" "containers_readers" {
  for_each   = toset(local.repository_readers)
  project    = data.google_project.project.project_id
  location   = google_artifact_registry_repository.containers.location
  repository = google_artifact_registry_repository.containers.name
  role       = "roles/artifactregistry.reader"
  member     = each.key
}

resource "google_artifact_registry_repository" "python" {
  project       = data.google_project.project.project_id
  location      = var.region
  repository_id = "python"
  description   = "Private Python package repository"
  format        = "PYTHON"
  depends_on    = [google_project_service.project]
}

resource "google_artifact_registry_repository_iam_member" "python_writers" {
  for_each   = toset(local.repository_writers)
  project    = data.google_project.project.project_id
  location   = google_artifact_registry_repository.python.location
  repository = google_artifact_registry_repository.python.name
  role       = "roles/artifactregistry.writer"
  member     = each.key
}

resource "google_artifact_registry_repository_iam_member" "python_readers" {
  for_each   = toset(var.dev_principals)
  project    = data.google_project.project.project_id
  location   = google_artifact_registry_repository.python.location
  repository = google_artifact_registry_repository.python.name
  role       = "roles/artifactregistry.reader"
  member     = each.key
}
