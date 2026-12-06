# Persistence layer: a managed data disk (block storage) attached to the app VM.
# cloud-init formats it on first use and mounts it at /srv/data, where Docker keeps its
# volumes, so the PostgreSQL data lives here and survives container rebuilds and redeploys.

resource "azurerm_managed_disk" "data" {
  name                 = "${var.name_prefix}-data-disk"
  resource_group_name  = var.resource_group_name
  location             = var.location
  storage_account_type = var.storage_account_type
  create_option        = "Empty"
  disk_size_gb         = var.disk_size_gb
  tags                 = var.tags
}

resource "azurerm_virtual_machine_data_disk_attachment" "data" {
  managed_disk_id    = azurerm_managed_disk.data.id
  virtual_machine_id = var.vm_id
  lun                = var.lun
  # Databases write a lot: no host cache, every write goes to the disk.
  caching = "None"
}
