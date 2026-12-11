terraform {
  required_version = ">= 1.10"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 8.0"
    }
  }

  # First run uses local state (the bucket does not exist yet).
  # After the first apply, copy backend.tf.example to backend.tf and run:
  #   terraform init -migrate-state
}

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    project = "lecturebox"
  }
}

provider "google-beta" {
  project               = var.project_id
  region                = var.region
  user_project_override = true
  billing_project       = var.project_id

  default_labels = {
    project = "lecturebox"
  }
}
