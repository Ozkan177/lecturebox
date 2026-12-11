# Non-secret values live here as defaults so CI and laptops apply the same thing.
# Values filled in later (AWS account, Entra IDs, CloudFront domain) are updated through a PR.

variable "project_id" {
  type    = string
  default = "lecturebox-339712"
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "state_bucket" {
  description = "Terraform state bucket created by infra/bootstrap/gcp."
  type        = string
  default     = "lecturebox-tfstate-lecturebox-339712"
}

variable "state_readers" {
  description = "Extra principals (e.g. user:someone@gmail.com) that may read Terraform state, used by the AWS stack's terraform_remote_state."
  type        = set(string)
  default     = []
}

variable "aws_account_id" {
  description = "AWS account ID (output of infra/aws)."
  type        = string
  default     = "906860090817"
}

variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "entra_tenant_id" {
  description = "Entra tenant (directory) ID."
  type        = string
  default     = "8373201c-b53f-4f69-9404-48f5cc68945b"
}

variable "entra_client_id" {
  description = "Entra app (client) ID, output of infra/entra."
  type        = string
  default     = "8e1afce1-477c-4d30-b40b-c8fd0da4838d"
}

variable "cloudfront_domain" {
  description = "CloudFront domain without scheme (output of infra/aws)."
  type        = string
  default     = "d2wujhuadylfw4.cloudfront.net"
}

variable "firebase_domain" {
  description = "Firebase Hosting default domain of this project (front end served from Google Cloud)."
  type        = string
  default     = "lecturebox-339712.web.app"
}
