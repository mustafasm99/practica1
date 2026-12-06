output "vm_id" {
  value = azurerm_linux_virtual_machine.app.id
}

output "vm_name" {
  value = azurerm_linux_virtual_machine.app.name
}

output "vm_size" {
  value = azurerm_linux_virtual_machine.app.size
}

output "public_ip" {
  value = azurerm_public_ip.app.ip_address
}

output "private_ip" {
  value = azurerm_network_interface.app.private_ip_address
}
