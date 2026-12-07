variable "subscription_id" {
  description = "Azure subscription ID (az account show --query id -o tsv)."
  type        = string
}

variable "location" {
  description = "Azure region for the state storage. Use the same one as the main stack. GDPR: EU regions only."
  type        = string
  default     = "westeurope"

  validation {
    # Same list as ../locals.tf: the state holds resource details, so it stays in the EU too.
    condition     = contains(["westeurope", "northeurope", "francecentral", "francesouth", "germanywestcentral", "germanynorth", "swedencentral", "swedensouth", "italynorth", "polandcentral", "spaincentral", "austriaeast", "belgiumcentral"], var.location)
    error_message = "GDPR: keep the Terraform state in an EU region (see ../locals.tf)."
  }
}

variable "project" {
  description = "Short project name, used in resource names."
  type        = string
  default     = "helpdesk"
}

variable "github_repository" {
  description = "GitHub repository allowed to sign in as the deploy identity, as owner/name (e.g. octocat/helpdesk). Null: no deploy identity."
  type        = string
  default     = null

  validation {
    condition     = var.github_repository == null || can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "Use owner/name, e.g. octocat/helpdesk."
  }
}

variable "github_oidc_subject" {
  description = <<-EOT
    The "sub" claim GitHub puts in the job's OIDC token, if it isn't the classic
    repo:OWNER/REPO:environment:ENV. Newer repositories send one with IDs, e.g.
    repo:octocat@123/helpdesk@456:environment:production. The exact value is in the
    AADSTS700213 error of a failed sign-in. Null: the classic format.
  EOT
  type        = string
  default     = null
}

variable "github_environment" {
  description = "Only jobs that run in this GitHub environment may sign in as the deploy identity."
  type        = string
  default     = "production"
}
