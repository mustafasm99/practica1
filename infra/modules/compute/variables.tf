variable "name_prefix" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "subnet_id" {
  description = "Subnet for the VM's network card (the public subnet)."
  type        = string
}

variable "vm_size" {
  description = "VM size. Standard_B1s is the cheapest that runs the stack; Standard_B2s if it is short of memory."
  type        = string
  default     = "Standard_B1s"
}

variable "admin_username" {
  description = "Login user on the VM. CI deploys as this user (DEPLOY_USER)."
  type        = string
  default     = "deploy"
}

variable "ssh_public_key" {
  description = "Contents of the public SSH key allowed to log in. Password login is disabled."
  type        = string
}

variable "data_disk_lun" {
  description = "LUN the persistence module attaches the data disk at; cloud-init mounts it."
  type        = number
  default     = 0
}

variable "tags" {
  type    = map(string)
  default = {}
}
