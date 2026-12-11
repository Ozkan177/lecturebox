output "project_id" {
  value = var.project_id
}

output "region" {
  value = var.region
}

output "state_bucket" {
  value = google_storage_bucket.tfstate.name
}

# GitHub variable GCP_WIF_PROVIDER
output "wif_provider" {
  value = google_iam_workload_identity_pool_provider.github.name
}

# GitHub variable GCP_CI_SERVICE_ACCOUNT
output "ci_service_account" {
  value = google_service_account.ci.email
}
