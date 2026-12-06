output "vnet_id" {
  value = azurerm_virtual_network.main.id
}

output "vnet_name" {
  value = azurerm_virtual_network.main.name
}

output "public_subnet_id" {
  value = azurerm_subnet.public.id
}

output "private_subnet_id" {
  value = azurerm_subnet.private.id
}

output "public_nsg_name" {
  value = azurerm_network_security_group.public.name
}

output "private_nsg_name" {
  value = azurerm_network_security_group.private.name
}
