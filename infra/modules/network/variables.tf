variable "name_prefix" {
  description = "Prefix for resource names, e.g. helpdesk-lab."
  type        = string
}

variable "resource_group_name" {
  type = string
}

variable "location" {
  type = string
}

variable "address_space" {
  description = "VNet address range."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  description = "Subnet for internet-facing machines (the app VM)."
  type        = string
  default     = "10.20.1.0/24"
}

variable "private_subnet_cidr" {
  description = "Subnet for the data tier: no internet in either direction."
  type        = string
  default     = "10.20.2.0/24"
}

variable "admin_source_cidrs" {
  description = "Addresses allowed to SSH to the VM, e.g. [\"203.0.113.7/32\"]."
  type        = list(string)
}

variable "web_ports" {
  description = "Ports the app is served on, open to the internet."
  type        = list(number)
  default     = [80, 443]
}

variable "tags" {
  type    = map(string)
  default = {}
}
