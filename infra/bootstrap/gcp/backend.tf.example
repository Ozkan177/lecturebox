# Copy to backend.tf after the first apply, then run: terraform init -migrate-state
terraform {
  backend "gcs" {
    bucket = "lecturebox-tfstate-lecturebox-339712"
    prefix = "bootstrap/gcp"
  }
}
