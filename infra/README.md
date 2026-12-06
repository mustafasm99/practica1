# Hito 3: Infrastructure as Code (Terraform on Azure) and the Reconciler pattern

This folder provisions the cloud infrastructure for the Helpdesk SaaS with Terraform on
**Azure for Students**. It then shows the **Reconciler pattern** working: drift is caused by
hand in the Azure Portal, Terraform detects it, and Terraform corrects it.

## 1. What gets built

```mermaid
flowchart TB
    Internet((Internet))
    Admin(("Admin IP"))
    subgraph RG["Resource group helpdesk-lab-rg"]
      subgraph VNET["VNet 10.20.0.0/16"]
        subgraph PUB["Public subnet 10.20.1.0/24<br/>NSG: 80/443 from Internet · 22 from admin IP · deny rest<br/>Route table: 0.0.0.0/0 → Internet"]
          VM["Ubuntu VM (Docker)<br/>nginx · API · PostgreSQL"]
        end
        subgraph PRIV["Private subnet 10.20.2.0/24<br/>NSG: 5432 only from public subnet · no internet out<br/>Route table: 0.0.0.0/0 → None"]
          DBT["Data tier<br/>(reserved for a managed database)"]
        end
      end
      DISK[("Managed data disk<br/>/srv/data: PostgreSQL volumes")]
      IP["Static public IP"]
    end
    Internet -->|HTTP| IP --> VM
    Admin -->|SSH| IP
    VM --- DISK
    VM -. 5432 .-> DBT
```

| Layer | Module | Azure resources |
|-------|--------|-----------------|
| Network | [modules/network](modules/network) | Virtual network, public and private subnets, two route tables, two network security groups (NSGs) with least-privilege rules |
| Compute | [modules/compute](modules/compute) | Ubuntu 24.04 VM (`Standard_B1s`), static public IP, network interface. cloud-init installs Docker and prepares `/opt/helpdesk` for [deploy.sh](../deploy/deploy.sh). |
| Persistence | [modules/persistence](modules/persistence) | Managed data disk (block storage), mounted at `/srv/data`. Docker keeps its volumes there, including PostgreSQL's data. |
| Remote state | [bootstrap](bootstrap) | Storage account and container for the state, with versioning. Access is through Azure AD only (no shared keys). |
| CD access (Hito 4) | [modules/cicd-access](modules/cicd-access), [bootstrap](bootstrap) | Managed identity that GitHub Actions signs in as with OIDC, with least-privilege roles on this resource group |

**Least privilege:**
- SSH is allowed only from the addresses in `admin_source_cidrs`. A validation rule refuses `0.0.0.0/0`.
- The database port is reachable only from the app subnet.
- The private subnet has no route to the internet, and its NSG blocks outbound internet traffic.
- The VM accepts SSH keys only; password login is off.

**GDPR:** `location` must be an EU region ([locals.tf](locals.tf)), and the Azure Policy
"Allowed locations" on the resource group refuses anything created elsewhere. See [docs/CD.md §8](../docs/CD.md#8-gdpr-eu-data-residency).

**Secrets:**
- `terraform.tfvars` and `backend.hcl` are git-ignored; only the `*.example` files are committed.
- The state is never stored in git.
- There are no cloud credentials in any file: Terraform uses your `az login` session.

Every module uses the standard files: `main.tf`, `variables.tf` and `outputs.tf`. The root module and the bootstrap also have `providers.tf`.

## 2. Prerequisites (once)

```powershell
winget install -e --id Hashicorp.Terraform
winget install -e --id Microsoft.AzureCLI
az login                                        # opens the browser
az account show --query "{name:name, id:id}"    # should show "Azure for Students"
ssh-keygen -t ed25519                            # if you have no ~/.ssh/id_ed25519.pub yet
```

## 3. Remote state (once per course)

The state lives in an Azure storage container. The `azurerm` backend **locks it with a
blob lease** during every `plan` and `apply`, so two runs can't corrupt it. Blob versioning
keeps every earlier version.

```powershell
cd infra/bootstrap
terraform init
terraform apply -var "subscription_id=$(az account show --query id -o tsv)"
terraform output -raw backend_hcl > ../backend.hcl     # git-ignored
cd ..
```

## 4. Configure and create the infrastructure

```powershell
cd infra
copy terraform.tfvars.example terraform.tfvars          # then edit it: subscription_id, your IP
terraform init -backend-config=backend.hcl
terraform plan -out=lab.tfplan
terraform apply lab.tfplan
```

Wait about 3 minutes after `apply` for cloud-init to install Docker. Then
`ssh deploy@<public_ip> docker version` should work.

To deploy the app to it automatically on every push to `main`, set up the CD pipeline:
**[docs/CD.md](../docs/CD.md)** (Hito 4). It checks this stack for drift before each deploy.
It opens SSH only for the runner's IP during the deploy, so `admin_source_cidrs` stays as it is.

---

## 5. Reconciler pattern experiment

Terraform works like a controller. **Desired state** is the code. **Observed state** is
what Azure actually has. `plan` computes the difference, and `apply` makes reality match the code.

Save every command's output in [evidence/](evidence) and every screenshot in
[docs/screenshots/](docs/screenshots). Then replace each *(paste …)* placeholder below with them.

### 5.1 Desired state

```powershell
terraform apply lab.tfplan 2>&1 | Tee-Object evidence/01-apply.txt
terraform output           2>&1 | Tee-Object evidence/01-outputs.txt
az network nsg rule show -g helpdesk-lab-rg --nsg-name helpdesk-lab-public-nsg -n allow-ssh-admin `
  --query "{rule:name, source:sourceAddressPrefixes, port:destinationPortRange}" -o table `
  2>&1 | Tee-Object evidence/01-ssh-rule.txt
```

- *(paste the end of `evidence/01-apply.txt`: `Apply complete! Resources: N added…`)*
- *(paste `evidence/01-ssh-rule.txt`: the SSH rule allows only your IP)*
- Screenshot `docs/screenshots/01-desired-state.png`: the resource group in the Portal, listing every resource.

### 5.2 Drift induction (manual change in the Portal)

1. In the Portal, open **Network security groups → helpdesk-lab-public-nsg → Inbound security rules**.
2. Open **allow-ssh-admin**, change **Source** from *IP Addresses* (your IP) to **Any**, then **Save**.
   This is a realistic and dangerous drift: SSH is now open to the whole internet.

- Screenshot `docs/screenshots/02-drift-portal.png`: the rule with Source **Any**.

Optional second drift: **Virtual machines → helpdesk-lab-app-vm → Size**, change it to
`Standard_B1ms`. The VM restarts.

### 5.3 Observation: Terraform detects the drift

```powershell
terraform plan -refresh-only -no-color 2>&1 | Tee-Object evidence/03-refresh-only.txt
terraform plan -detailed-exitcode -no-color 2>&1 | Tee-Object evidence/03-plan-drift.txt
"exit code: $LASTEXITCODE  (0 = no changes, 2 = changes needed)" | Tee-Object -Append evidence/03-plan-drift.txt
```

- `-refresh-only` reports **"Objects have changed outside of Terraform"** and shows the observed values.
- The normal `plan` shows the exact difference on `module.network.azurerm_network_security_group.public`.
  The `allow-ssh-admin` rule as observed (source `*`) is removed, and the rule as declared
  (source = your IP) is added back. It ends with `Plan: 0 to add, 1 to change, 0 to destroy`
  and exits with code **2**.

*(paste the relevant part of `evidence/03-plan-drift.txt`)*

### 5.4 Reconciliation: Terraform corrects the infrastructure

```powershell
terraform apply -auto-approve -no-color 2>&1 | Tee-Object evidence/04-apply-reconcile.txt
terraform plan -detailed-exitcode -no-color 2>&1 | Tee-Object evidence/04-plan-after.txt
"exit code: $LASTEXITCODE" | Tee-Object -Append evidence/04-plan-after.txt
```

- `apply` changes only the drifted resource: `Apply complete! Resources: 0 added, 1 changed, 0 destroyed`.
- The plan afterwards reports **"No changes. Your infrastructure matches the configuration."** with exit code **0**.
- Screenshot `docs/screenshots/04-reconciled-portal.png`: the SSH rule's source is your IP again.

*(paste `evidence/04-apply-reconcile.txt` and `evidence/04-plan-after.txt`)*

---

## 6. Teardown verification

Run this after every lab session, so nothing keeps using credit:

```powershell
terraform destroy -auto-approve -no-color 2>&1 | Tee-Object evidence/05-destroy.txt
az group exists -n helpdesk-lab-rg 2>&1 | Tee-Object -Append evidence/05-destroy.txt          # false
az resource list --tag environment=lab --query "length(@)" 2>&1 | Tee-Object -Append evidence/05-destroy.txt   # 0
```

- `Destroy complete! Resources: N destroyed.`, then `false` for the resource group.
- Screenshot `docs/screenshots/05-destroyed.png`: **Resource groups** in the Portal without `helpdesk-lab-rg`.
- Screenshot `docs/screenshots/05-cost.png`: **Cost Management → Cost analysis** for the subscription.

*(paste `evidence/05-destroy.txt`)*

The remote state (`helpdesk-tfstate-rg`) is kept between sessions and costs a few cents a
month. At the end of the course, remove it too: `cd bootstrap; terraform destroy`.

## 7. Cost

The lab only exists while you work. Run `terraform destroy` at the end of each session.

| Resource | Notes |
|----------|-------|
| VM `Standard_B1s` | Smallest size that runs the stack; billed only while it exists |
| Data disk 16 GB StandardSSD, static public IP, OS disk | A few euros a month if left running |
| Storage account (state) | A few cents a month |

Check real numbers in **Cost Management** and set a budget alert there (for example €5).

## 8. Troubleshooting

| Problem | Fix |
|---------|-----|
| `Invalid value for variable` … `GDPR` | `location` must be one of the EU regions in [locals.tf](locals.tf). |
| `RequestDisallowedByAzure` / `disallowed by policy` | Azure for Students only allows some regions. Find them with `az policy assignment list --query "[].parameters.listOfAllowedLocations.value" -o json`, then set `location` in `terraform.tfvars` and in the bootstrap. |
| `SkuNotAvailable` for the VM | That size is sold out in the region: try `Standard_B1ms`/`Standard_B2s`, or another allowed region. |
| `Error acquiring the state lock` | Another plan/apply is running, or one crashed. Wait, or run `terraform force-unlock <ID>` once you're sure nothing is running. |
| `403 … AuthorizationPermissionMismatch` on `init` | The role assignment from bootstrap takes 1–2 minutes to apply. Run `init` again. |
| SSH refused | Your IP changed. Update `admin_source_cidrs` and run `apply`. |

## Files

```
infra/
├── providers.tf  main.tf  variables.tf  outputs.tf     root module (resource group, GDPR policy, modules)
├── locals.tf                                           GDPR: the EU regions allowed
├── terraform.tfvars.example  backend.hcl.example       copy without .example (git-ignored)
├── modules/{network,compute,persistence}/              main.tf · variables.tf · outputs.tf
├── modules/cicd-access/                                least-privilege roles for the CD pipeline (Hito 4)
├── bootstrap/                                          remote state storage, CD identity (OIDC)
├── evidence/  docs/screenshots/                        experiment outputs
└── .terraform.lock.hcl                                 pinned provider versions (committed)
```
