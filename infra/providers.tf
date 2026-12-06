terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }

  # Remote state in Azure Storage, created by ./bootstrap. Locking is built in: every plan and
  # apply takes a lease on the state blob, so two runs can never write it at the same time.
  # The settings are in backend.hcl (git-ignored): terraform init -backend-config=backend.hcl
  backend "azurerm" {}
}

provider "azurerm" {
  features {
    resource_group {
      # terraform destroy must remove everything, even resources Azure added on its own.
      prevent_deletion_if_contains_resources = false
    }
  }
  subscription_id = var.subscription_id
}
