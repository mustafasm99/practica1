# Least-privilege access for the GitHub Actions deploy identity (Hito 4).
#
# The identity signs in with OIDC (no stored password or key) and can only:
#   - read the lab resource group, so the drift audit (terraform plan) can compare it with the code
#   - add and remove inbound NSG rules, so the deploy can open SSH for the runner's own IP
#     for the duration of one deploy
#   - run a command on the VM, used only to read the VM's SSH host key (to pin known_hosts)
# It cannot create, change or delete the VM, disks, network or anything outside this group.
# Only with can_reconcile = true does it get Contributor, so it can apply Terraform itself.

resource "azurerm_role_assignment" "reader" {
  scope                = var.resource_group_id
  role_definition_name = "Reader"
  principal_id         = var.principal_id
  principal_type       = "ServicePrincipal"
  description          = "GitHub Actions CD: drift audit (terraform plan)."
}

resource "azurerm_role_definition" "deployer" {
  name        = "${var.name_prefix}-cd-deployer"
  scope       = var.resource_group_id
  description = "GitHub Actions CD: open/close the temporary SSH rule for the runner and read the VM host key. Nothing else."

  permissions {
    actions = [
      "Microsoft.Network/networkSecurityGroups/read",
      "Microsoft.Network/networkSecurityGroups/securityRules/read",
      "Microsoft.Network/networkSecurityGroups/securityRules/write",
      "Microsoft.Network/networkSecurityGroups/securityRules/delete",
      "Microsoft.Compute/virtualMachines/read",
      "Microsoft.Compute/virtualMachines/runCommand/action",
    ]
    not_actions = []
  }

  assignable_scopes = [var.resource_group_id]
}

resource "azurerm_role_assignment" "deployer" {
  scope              = var.resource_group_id
  role_definition_id = azurerm_role_definition.deployer.role_definition_resource_id
  principal_id       = var.principal_id
  principal_type     = "ServicePrincipal"
  description        = "GitHub Actions CD: temporary SSH rule and host key."
}

resource "azurerm_role_assignment" "reconciler" {
  count = var.can_reconcile ? 1 : 0

  scope                = var.resource_group_id
  role_definition_name = "Contributor"
  principal_id         = var.principal_id
  principal_type       = "ServicePrincipal"
  description          = "GitHub Actions CD: apply Terraform to reconcile drift (cicd_can_reconcile = true)."
}
