variable "region" {
  description = "Home region of the AWS account."
  type        = string
  default     = "eu-north-1"
}

variable "github_repository" {
  description = "owner/name of the only repository allowed to use the CI role."
  type        = string
  default     = "Ozkan177/lecturebox"
}

# Repositories created after mid-2026 get GitHub's immutable OIDC subject claim:
# repo:<owner>@<owner_id>/<repo>@<repo_id>:... Both formats are trusted.
variable "github_owner_id" {
  type    = string
  default = "167239510"
}

variable "github_repository_id" {
  type    = string
  default = "1492616732"
}
