terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.8"
    }
  }

  # Bucket created by infra/bootstrap/aws. The account ID is not a secret.
  backend "s3" {
    bucket       = "lecturebox-tfstate-ACCOUNT_ID"
    key          = "aws/terraform.tfstate"
    region       = "eu-north-1"
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "lecturebox"
    }
  }
}
