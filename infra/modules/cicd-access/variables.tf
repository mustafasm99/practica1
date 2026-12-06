variable "name_prefix" {
  description = "Prefix for resource names, e.g. helpdesk-lab."
  type        = string
}

variable "resource_group_id" {
  description = "The lab resource group: every permission granted here is limited to it."
  type        = string
}

variable "principal_id" {
  description = "Principal (object) ID of the GitHub Actions managed identity."
  type        = string
}

variable "can_reconcile" {
  description = "Also grant Contributor on the resource group, so the pipeline can apply Terraform to undo drift."
  type        = bool
  default     = false
}
