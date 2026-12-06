output "resource_group" {
  description = "Everything Terraform created is in this resource group."
  value       = azurerm_resource_group.main.name
}

output "public_ip" {
  description = "The app VM's address. The CD workflow reads it from the state."
  value       = module.compute.public_ip
}

output "app_url" {
  value = "http://${module.compute.public_ip}"
}

output "ssh_command" {
  value = "ssh deploy@${module.compute.public_ip}"
}

output "vm_name" {
  value = module.compute.vm_name
}

output "vm_size" {
  value = module.compute.vm_size
}

output "vnet_name" {
  value = module.network.vnet_name
}

output "public_nsg_name" {
  description = "Security group of the app subnet (drift experiment: edit its SSH rule in the Portal)."
  value       = module.network.public_nsg_name
}

output "private_nsg_name" {
  value = module.network.private_nsg_name
}

output "data_disk" {
  value = "${module.persistence.disk_name} (${module.persistence.disk_size_gb} GB)"
}

output "location" {
  description = "GDPR: the EU region holding the VM and the data disk."
  value       = azurerm_resource_group.main.location
}
