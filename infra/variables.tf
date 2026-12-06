# Values go in terraform.tfvars (git-ignored; copy terraform.tfvars.example).

variable "subscription_id" {
  description = "Azure subscription ID (az account show --query id -o tsv)."
  type        = string
}

variable "location" {
  description = "Azure region. Azure for Students only allows some regions: see README if apply is refused."
  type        = string
  default     = "westeurope"
}

variable "project" {
  description = "Short project name, used in resource names and tags."
  type        = string
  default     = "helpdesk"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,11}$", var.project))
    error_message = "Use 3-12 lowercase letters and digits."
  }
}

variable "environment" {
  description = "Environment name, used in resource names and tags."
  type        = string
  default     = "lab"
}

variable "admin_source_cidrs" {
  description = "Addresses allowed to SSH to the VM. Your own IP: curl -s https://api.ipify.org, then add /32."
  type        = list(string)

  validation {
    condition     = length(var.admin_source_cidrs) > 0 && alltrue([for cidr in var.admin_source_cidrs : can(cidrhost(cidr, 0)) && !contains(["0.0.0.0/0", "::/0"], cidr)])
    error_message = "List at least one valid CIDR, and never 0.0.0.0/0: SSH must not be open to the whole internet."
  }
}

variable "ssh_public_key_path" {
  description = "Public key for SSH to the VM (create one with: ssh-keygen -t ed25519)."
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
}

variable "vm_size" {
  description = "VM size. Changing it in the Azure Portal is one of the drift experiments."
  type        = string
  default     = "Standard_B1s"
}

variable "data_disk_size_gb" {
  description = "Size of the data disk for PostgreSQL."
  type        = number
  default     = 16
}

variable "owner" {
  description = "Who to ask about these resources (tag)."
  type        = string
  default     = "student"
}
