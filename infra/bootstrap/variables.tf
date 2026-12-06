variable "subscription_id" {
  description = "Azure subscription ID (az account show --query id -o tsv)."
  type        = string
}

variable "location" {
  description = "Azure region for the state storage. Use the same one as the main stack."
  type        = string
  default     = "westeurope"
}

variable "project" {
  description = "Short project name, used in resource names."
  type        = string
  default     = "helpdesk"
}
