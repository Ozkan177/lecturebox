terraform {
  required_version = ">= 1.10"

  required_providers {
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }

  # Same GCS bucket as the GCP stacks, separate prefix.
  backend "gcs" {
    bucket = "lecturebox-tfstate-lecturebox-339712"
    prefix = "entra"
  }
}

# Auth: az login --allow-no-subscriptions (no Azure subscription is needed for Entra ID).
provider "azuread" {
  tenant_id = var.tenant_id
}
