# Values coming from the GCP stack are plain defaults: they are not secrets and do not change,
# so the stacks can be applied in order (gcp -> aws -> entra) without a dependency cycle.

variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "api_url" {
  description = "Cloud Run URL (output api_url of infra/gcp). The Lambda posts its result here."
  type        = string
  default     = "https://lecturebox-api-3x3iuffulq-uc.a.run.app"
}

variable "gcp_service_account_unique_id" {
  description = "Unique ID of the Cloud Run service account (output api_service_account_unique_id of infra/gcp)."
  type        = string
  default     = "116813882991281375326"
}

variable "gcp_token_audience" {
  description = "Audience of the Google ID token Cloud Run requests (TOKEN_AUDIENCE in backend/app/storage.py)."
  type        = string
  default     = "lecturebox-aws"
}

variable "dev_origin" {
  description = "Local Vite dev server, allowed by the uploads bucket CORS."
  type        = string
  default     = "http://localhost:5173"
}

variable "lambda_package_dir" {
  description = "Folder with handler.py and its dependencies, built by functions/pdf_processor/package.py."
  type        = string
  default     = "../../build/pdf_processor"
}

variable "enable_cloudfront" {
  description = "Create the CloudFront distribution. New AWS accounts must be verified by AWS Support before CloudFront can be used."
  type        = bool
  default     = false
}

variable "firebase_origin" {
  description = "Firebase Hosting origin of the front end (output of the Firebase setup in infra/bootstrap/gcp)."
  type        = string
  default     = "https://lecturebox-339712.web.app"
}
