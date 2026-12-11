terraform {
  required_version = ">= 1.10"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }

  backend "gcs" {
    bucket = "lecturebox-tfstate-lecturebox-339712"
    prefix = "gcp"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    project = "lecturebox"
  }
}
