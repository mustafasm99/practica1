variable "name_prefix" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "vm_id" {
  description = "VM the data disk is attached to."
  type        = string
}

variable "disk_size_gb" {
  description = "Size of the data disk (PostgreSQL data, Docker images, backups)."
  type        = number
  default     = 16
}

variable "storage_account_type" {
  description = "Disk type: Standard_LRS (HDD, cheapest), StandardSSD_LRS or Premium_LRS."
  type        = string
  default     = "StandardSSD_LRS"
}

variable "lun" {
  description = "Logical unit number on the VM; cloud-init looks for the disk at this LUN."
  type        = number
  default     = 0
}

variable "tags" {
  type    = map(string)
  default = {}
}
