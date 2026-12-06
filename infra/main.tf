# Helpdesk SaaS infrastructure on Azure: everything lives in one resource group, so
# terraform destroy removes all of it (and all its cost) in one step.
#
#   network      VNet, public + private subnet, route tables, NSGs
#   compute      Ubuntu VM with Docker, public IP           (public subnet)
#   persistence  managed data disk for PostgreSQL           (attached to the VM)
#   cicd-access  least-privilege access for the GitHub Actions deploy identity
#
# GDPR: everything is created in var.location, which must be an EU region, and an Azure Policy
# on the resource group refuses any resource created elsewhere.

locals {
  name_prefix = "${var.project}-${var.environment}"

  # The key itself when given (CI), otherwise read from the file (local runs).
  ssh_public_key = var.ssh_public_key != null ? trimspace(var.ssh_public_key) : trimspace(file(pathexpand(var.ssh_public_key_path)))

  # Tags on every resource: who owns it, and that changes must go through Terraform.
  tags = {
    project     = var.project
    environment = var.environment
    owner       = var.owner
    managed-by  = "terraform"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "${local.name_prefix}-rg"
  location = var.location
  tags     = local.tags
}

# GDPR data residency, enforced by Azure itself: the built-in "Allowed locations" policy refuses
# any resource in this group outside the chosen EU region, even one created by hand in the Portal.
resource "azurerm_resource_group_policy_assignment" "eu_only" {
  name                 = "${local.name_prefix}-allowed-locations"
  display_name         = "GDPR: resources only in ${var.location} (EU)"
  resource_group_id    = azurerm_resource_group.main.id
  policy_definition_id = "/providers/Microsoft.Authorization/policyDefinitions/e56962a6-4747-49cd-b67b-bf8b01975c4c"
  parameters = jsonencode({
    listOfAllowedLocations = { value = [var.location] }
  })
}

module "network" {
  source = "./modules/network"

  name_prefix         = local.name_prefix
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  admin_source_cidrs  = var.admin_source_cidrs
  tags                = local.tags
}

module "compute" {
  source = "./modules/compute"

  name_prefix         = local.name_prefix
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  subnet_id           = module.network.public_subnet_id
  vm_size             = var.vm_size
  ssh_public_key      = local.ssh_public_key
  data_disk_lun       = 0
  tags                = local.tags

  # The NSG must protect the subnet before the VM is reachable.
  depends_on = [module.network]
}

module "persistence" {
  source = "./modules/persistence"

  name_prefix         = local.name_prefix
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  vm_id               = module.compute.vm_id
  disk_size_gb        = var.data_disk_size_gb
  lun                 = 0
  tags                = local.tags
}

module "cicd_access" {
  source = "./modules/cicd-access"
  count  = var.cicd_principal_id == null ? 0 : 1

  name_prefix       = local.name_prefix
  resource_group_id = azurerm_resource_group.main.id
  principal_id      = var.cicd_principal_id
  can_reconcile     = var.cicd_can_reconcile
}
