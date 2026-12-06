# Bootstrap: creates the place where the main stack keeps its Terraform state.
# It has to exist before the main stack can use it, so this one small stack keeps its own
# state locally (bootstrap/terraform.tfstate, git-ignored). Run it once; keep it for the course.

terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
  # The storage account has key access switched off: use your Azure AD sign-in for its data too.
  storage_use_azuread = true
}
