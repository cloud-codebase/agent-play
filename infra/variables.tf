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

variable "project_id" {
  type        = string
  description = "Project identifier"
}

variable "terraform_state_bucket" {
  type        = string
  description = "Bucket for Terraform state"
}

variable "terraform_sa_email" {
  type        = string
  description = "Terrafom SA email "
}

variable "region" {
  type        = string
  description = "Google Cloud region for resources"
}

variable "multi_region" {
  type        = string
  description = "Google Cloud multi-region for resources"
}

variable "iap_client_id" {
  type        = string
  sensitive   = true
  description = "Customer Oauth client identifier"
}

variable "iap_client_secret" {
  type        = string
  sensitive   = true
  description = "Customer Oauth client secret"
}

variable "agent_dummy_image_port" {
  type        = string
  description = "Agent Engine dummy container image port"
  default     = "8080"
}

variable "agent_dummy_image_uri" {
  type        = string
  description = "Agent Engine dummy container image URI"
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "dev_principals" {
  type        = list(string)
  description = "IAM principals (e.g. user:alice@example.com) granted developer access to invoke docs-service and use 3LO auth"
  default     = []
}

variable "customer_reader_groups" {
  type        = map(string)
  description = "Map of customer key to IAM group principal (e.g. group:cust-readers@example.com) granted customer documentation access"
  default     = {}
}
