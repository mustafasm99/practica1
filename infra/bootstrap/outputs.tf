output "storage_account_name" {
  value = azurerm_storage_account.state.name
}

# Paste into ../backend.hcl (see README.md, step 2).
output "backend_hcl" {
  description = "Contents for infra/backend.hcl."
  value       = <<-EOT
    resource_group_name  = "${azurerm_resource_group.state.name}"
    storage_account_name = "${azurerm_storage_account.state.name}"
    container_name       = "${azurerm_storage_container.state.name}"
    key                  = "${var.project}/lab.tfstate"
    use_azuread_auth     = true
  EOT
}

# ---- For GitHub (Settings > Environments > production > secrets) and ../terraform.tfvars ----

output "github_client_id" {
  description = "GitHub secret AZURE_CLIENT_ID."
  value       = one(azurerm_user_assigned_identity.github[*].client_id)
}

output "github_tenant_id" {
  description = "GitHub secret AZURE_TENANT_ID."
  value       = data.azurerm_client_config.current.tenant_id
}

output "cicd_principal_id" {
  description = "cicd_principal_id in ../terraform.tfvars: the main stack grants this identity its permissions."
  value       = one(azurerm_user_assigned_identity.github[*].principal_id)
}
