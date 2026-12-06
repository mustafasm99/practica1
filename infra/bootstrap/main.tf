data "azurerm_client_config" "current" {}

# Storage account names are global across Azure: a random suffix keeps ours unique.
resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_resource_group" "state" {
  name     = "${var.project}-tfstate-rg"
  location = var.location
  tags = {
    project    = var.project
    purpose    = "terraform-state"
    managed-by = "terraform"
  }
}

resource "azurerm_storage_account" "state" {
  name                     = "${var.project}tfstate${random_string.suffix.result}"
  resource_group_name      = azurerm_resource_group.state.name
  location                 = azurerm_resource_group.state.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  account_kind             = "StorageV2"

  # Security: HTTPS and TLS 1.2 only, nothing public, no shared keys (Azure AD sign-in only).
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true

  blob_properties {
    # Every state write keeps the previous version, so a broken state can be restored.
    versioning_enabled = true
    delete_retention_policy {
      days = 14
    }
    container_delete_retention_policy {
      days = 14
    }
  }

  tags = azurerm_resource_group.state.tags
}

resource "azurerm_storage_container" "state" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.state.id
  container_access_type = "private"
}

# Lets the signed-in user read and write state blobs with their Azure AD identity.
# The azurerm backend locks the state with a lease on the blob during every plan/apply.
resource "azurerm_role_assignment" "state_writer" {
  scope                = azurerm_storage_account.state.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}
