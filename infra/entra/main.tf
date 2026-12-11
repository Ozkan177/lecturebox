locals {
  # SPA redirect URIs. The frontend must use exactly these (origin + "/").
  redirect_uris = compact([
    "http://localhost:5173/",
    var.cloudfront_domain == "" ? "" : "https://${var.cloudfront_domain}/",
    var.firebase_domain == "" ? "" : "https://${var.firebase_domain}/",
  ])
}

data "azuread_client_config" "current" {}

data "azuread_application_published_app_ids" "well_known" {}

data "azuread_service_principal" "msgraph" {
  client_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]
}

resource "random_uuid" "access_as_user" {}

# One app registration is both the SPA (frontend) and the protected API (backend).
resource "azuread_application" "lecturebox" {
  display_name     = "LectureBox"
  sign_in_audience = "AzureADMyOrg"
  owners           = [data.azuread_client_config.current.object_id]

  api {
    requested_access_token_version = 2

    oauth2_permission_scope {
      id                         = random_uuid.access_as_user.result
      value                      = "access_as_user"
      type                       = "User"
      enabled                    = true
      admin_consent_display_name = "Access LectureBox API"
      admin_consent_description  = "Allows the LectureBox web app to call the LectureBox API as the signed-in user."
      user_consent_display_name  = "Access LectureBox"
      user_consent_description   = "Allows LectureBox to list and upload notes on your behalf."
    }
  }

  single_page_application {
    redirect_uris = local.redirect_uris
  }

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    dynamic "resource_access" {
      for_each = ["openid", "profile", "offline_access", "User.Read"]
      content {
        id   = data.azuread_service_principal.msgraph.oauth2_permission_scope_ids[resource_access.value]
        type = "Scope"
      }
    }
  }

  # identifier_uris is managed by azuread_application_identifier_uri below. Without this,
  # every update of this resource wipes api://<client-id> and sign-in fails with AADSTS500011.
  lifecycle {
    ignore_changes = [identifier_uris]
  }
}

# api://<client-id>, set separately because the client ID is only known after creation.
resource "azuread_application_identifier_uri" "lecturebox" {
  application_id = azuread_application.lecturebox.id
  identifier_uri = "api://${azuread_application.lecturebox.client_id}"
}

resource "azuread_service_principal" "lecturebox" {
  client_id = azuread_application.lecturebox.client_id
  owners    = [data.azuread_client_config.current.object_id]
}

# Tenant-wide admin consent so users are not shown a consent prompt during the demo.
resource "azuread_service_principal_delegated_permission_grant" "self" {
  service_principal_object_id          = azuread_service_principal.lecturebox.object_id
  resource_service_principal_object_id = azuread_service_principal.lecturebox.object_id
  claim_values                         = ["access_as_user"]
}

resource "azuread_service_principal_delegated_permission_grant" "msgraph" {
  service_principal_object_id          = azuread_service_principal.lecturebox.object_id
  resource_service_principal_object_id = data.azuread_service_principal.msgraph.object_id
  claim_values                         = ["openid", "profile", "offline_access", "User.Read"]
}
