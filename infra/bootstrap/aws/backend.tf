# Copy to backend.tf after the first (local-state) apply, replace 906860090817, then run:
#   terraform init -migrate-state
terraform {
  backend "s3" {
    bucket       = "lecturebox-tfstate-906860090817"
    key          = "bootstrap/aws/terraform.tfstate"
    region       = "eu-north-1"
    use_lockfile = true
    encrypt      = true
  }
}
