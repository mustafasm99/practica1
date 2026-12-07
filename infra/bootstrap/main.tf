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

# ---- GitHub Actions deploy identity (Hito 4) --------------------------------------
# A managed identity that GitHub Actions signs in as with OIDC: GitHub gives each job a
# short-lived signed token, and Azure trusts it only for jobs of this repository that run in
# the "production" environment. No password, client secret or key exists anywhere.
# Its permissions on the lab resource group are granted by the main stack (modules/cicd-access).

resource "azurerm_user_assigned_identity" "github" {
  count = var.github_repository == null ? 0 : 1

  name                = "${var.project}-github-cd"
  resource_group_name = azurerm_resource_group.state.name
  location            = azurerm_resource_group.state.location
  tags                = azurerm_resource_group.state.tags
}

resource "azurerm_federated_identity_credential" "github" {
  count = var.github_repository == null ? 0 : 1

  name      = "github-${var.github_environment}"
  parent_id = azurerm_user_assigned_identity.github[0].id
  audience  = ["api://AzureADTokenExchange"]
  issuer    = "https://token.actions.githubusercontent.com"
  subject   = coalesce(var.github_oidc_subject, "repo:${var.github_repository}:environment:${var.github_environment}")
}

# The pipeline reads and locks the state: blob data access to the state container only,
# not to the rest of the storage account.
resource "azurerm_role_assignment" "github_state" {
  count = var.github_repository == null ? 0 : 1

  scope                = "${azurerm_storage_account.state.id}/blobServices/default/containers/${azurerm_storage_container.state.name}"
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.github[0].principal_id
  principal_type       = "ServicePrincipal"
  description          = "GitHub Actions CD: read and lock the Terraform state."
}

# Lets terraform init find the storage account (metadata only; shared keys are disabled).
resource "azurerm_role_assignment" "github_state_reader" {
  count = var.github_repository == null ? 0 : 1

  scope                = azurerm_storage_account.state.id
  role_definition_name = "Reader"
  principal_id         = azurerm_user_assigned_identity.github[0].principal_id
  principal_type       = "ServicePrincipal"
  description          = "GitHub Actions CD: find the state storage account."
}
