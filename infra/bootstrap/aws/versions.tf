terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # First apply runs with local state. Afterwards copy backend.tf.example to backend.tf
  # and run `terraform init -migrate-state` to move the state into the bucket created here.
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "lecturebox"
    }
  }
}
