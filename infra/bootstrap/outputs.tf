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
