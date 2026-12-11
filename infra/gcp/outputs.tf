output "api_url" {
  value = google_cloud_run_v2_service.api.uri
}

output "api_service_account_email" {
  value = google_service_account.api.email
}

# Used by infra/aws in the lecturebox-gcp-uploader trust policy (accounts.google.com:sub).
output "api_service_account_unique_id" {
  value = google_service_account.api.unique_id
}

output "artifact_registry" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.api.repository_id}"
}

output "callback_secret_id" {
  value = google_secret_manager_secret.callback_key.secret_id
}
