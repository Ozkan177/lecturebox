output "tenant_id" {
  value = var.tenant_id
}

# GitHub variable ENTRA_CLIENT_ID, and aud of the access token.
output "client_id" {
  value = azuread_application.lecturebox.client_id
}

output "api_scope" {
  value = "api://${azuread_application.lecturebox.client_id}/access_as_user"
}

output "redirect_uris" {
  value = local.redirect_uris
}
