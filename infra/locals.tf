# GDPR (RGPD): Azure regions located in European Union member states. Personal data (the
# PostgreSQL disk), the VM and the Terraform state may only be placed in one of these.
# Norway, Switzerland and the UK are left out on purpose: they are not EU members.
locals {
  eu_regions = ["westeurope", "northeurope", "francecentral", "francesouth", "germanywestcentral", "germanynorth", "swedencentral", "swedensouth", "italynorth", "polandcentral", "spaincentral", "austriaeast", "belgiumcentral"]
}
