output "deployer_role_name" {
  description = "Custom role with the deploy-time permissions."
  value       = azurerm_role_definition.deployer.name
}

output "roles" {
  description = "Roles the GitHub Actions identity holds on the lab resource group."
  value       = concat(["Reader", azurerm_role_definition.deployer.name], var.can_reconcile ? ["Contributor"] : [])
}
