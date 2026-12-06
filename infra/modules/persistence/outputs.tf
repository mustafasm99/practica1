output "disk_id" {
  value = azurerm_managed_disk.data.id
}

output "disk_name" {
  value = azurerm_managed_disk.data.name
}

output "disk_size_gb" {
  value = azurerm_managed_disk.data.disk_size_gb
}
