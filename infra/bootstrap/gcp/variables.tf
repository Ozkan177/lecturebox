variable "project_id" {
  description = "GCP project ID."
  type        = string
  default     = "lecturebox-339712"
}

variable "region" {
  description = "Default GCP region."
  type        = string
  default     = "us-central1"
}

variable "github_repository" {
  description = "GitHub repository (owner/name) allowed to authenticate through Workload Identity Federation."
  type        = string
  default     = "Ozkan177/lecturebox"
}

variable "ci_project_roles" {
  description = "Project-level roles for the CI service account, enough to apply infra/gcp and deploy Cloud Run."
  type        = set(string)
  default = [
    "roles/run.admin",
    "roles/artifactregistry.admin",
    "roles/datastore.owner",
    "roles/secretmanager.admin",
    "roles/iam.serviceAccountAdmin",
    "roles/iam.serviceAccountUser",
    "roles/resourcemanager.projectIamAdmin",
    "roles/serviceusage.serviceUsageConsumer",
    "roles/firebasehosting.admin",
  ]
}
