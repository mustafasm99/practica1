# Helpdesk SaaS infrastructure on Azure: everything lives in one resource group, so
# terraform destroy removes all of it (and all its cost) in one step.
#
#   network      VNet, public + private subnet, route tables, NSGs
#   compute      Ubuntu VM with Docker, public IP           (public subnet)
#   persistence  managed data disk for PostgreSQL           (attached to the VM)

locals {
  name_prefix = "${var.project}-${var.environment}"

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
  ssh_public_key      = file(pathexpand(var.ssh_public_key_path))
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
