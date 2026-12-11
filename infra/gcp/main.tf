locals {
  aws_role_arn   = var.aws_account_id == "" ? "" : "arn:aws:iam::${var.aws_account_id}:role/lecturebox-gcp-uploader"
  uploads_bucket = var.aws_account_id == "" ? "" : "lecturebox-uploads-${var.aws_account_id}"

  cors_origins = compact([
    "http://localhost:5173",
    var.cloudfront_domain == "" ? "" : "https://${var.cloudfront_domain}",
    var.firebase_domain == "" ? "" : "https://${var.firebase_domain}",
  ])
}

# ---------------------------------------------------------------------------
# Firestore (Native mode, default database = free tier)
# ---------------------------------------------------------------------------
resource "google_firestore_database" "default" {
  name        = "(default)"
  location_id = "nam5"
  type        = "FIRESTORE_NATIVE"

  delete_protection_state = "DELETE_PROTECTION_DISABLED"
  deletion_policy         = "DELETE" # so terraform destroy really removes it after the demo
}

# ---------------------------------------------------------------------------
# Artifact Registry (container images for Cloud Run)
# ---------------------------------------------------------------------------
resource "google_artifact_registry_repository" "api" {
  repository_id = "lecturebox"
  location      = var.region
  format        = "DOCKER"
  description   = "LectureBox API images"

  # Stay under the 0.5 GB free storage: keep only the latest images.
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "keep-latest-3"
    action = "KEEP"
    most_recent_versions {
      keep_count = 3
    }
  }
  cleanup_policies {
    id     = "delete-older"
    action = "DELETE"
    condition {
      older_than = "86400s"
    }
  }
}

# ---------------------------------------------------------------------------
# Runtime service account for Cloud Run
# ---------------------------------------------------------------------------
resource "google_service_account" "api" {
  account_id   = "lecturebox-api"
  display_name = "LectureBox API (Cloud Run)"
}

resource "google_project_iam_member" "api_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.api.email}"
}

# ---------------------------------------------------------------------------
# Secret Manager: callback HMAC key (value is added by hand, never in Terraform)
# ---------------------------------------------------------------------------
resource "google_secret_manager_secret" "callback_key" {
  secret_id = "lecturebox-callback-key"

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "api_callback_key" {
  secret_id = google_secret_manager_secret.callback_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.api.email}"
}

# ---------------------------------------------------------------------------
# Cloud Run API (placeholder image; CI deploys the real image)
# ---------------------------------------------------------------------------
resource "google_cloud_run_v2_service" "api" {
  name                = "lecturebox-api"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account = google_service_account.api.email

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    containers {
      image = "us-docker.pkg.dev/cloudrun/container/hello"

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true # CPU only while handling requests
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "ENTRA_TENANT_ID"
        value = var.entra_tenant_id
      }
      env {
        name  = "ENTRA_CLIENT_ID"
        value = var.entra_client_id
      }
      env {
        name  = "CORS_ORIGINS"
        value = join(",", local.cors_origins)
      }
      env {
        name  = "AWS_REGION"
        value = var.aws_region
      }
      env {
        name  = "AWS_ROLE_ARN"
        value = local.aws_role_arn
      }
      env {
        name  = "UPLOADS_BUCKET"
        value = local.uploads_bucket
      }
      # HMAC key for POST /internal/processed. The value is added by hand
      # (gcloud secrets versions add); a version must exist before this applies.
      env {
        name = "CALLBACK_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.callback_key.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }

  depends_on = [
    google_project_iam_member.api_firestore,
    google_secret_manager_secret_iam_member.api_callback_key,
  ]
}

# Authentication happens inside the app (Entra JWT / HMAC), so the service is publicly invokable.
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.api.name
  location = google_cloud_run_v2_service.api.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# ---------------------------------------------------------------------------
# State bucket read access for the AWS stack (terraform_remote_state)
# ---------------------------------------------------------------------------
resource "google_storage_bucket_iam_member" "state_readers" {
  for_each = var.state_readers

  bucket = var.state_bucket
  role   = "roles/storage.objectViewer"
  member = each.value
}
