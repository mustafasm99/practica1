# Terraform

All cloud infrastructure is code in [infra/](../infra): nothing is created by hand in the Azure
Portal. This page explains how the Terraform code is organised and how to work with it. For
the step-by-step setup and the Reconciler (drift) experiment, see [infra/README.md](../infra/README.md).
For what the resources are and how they fit together, see [Infrastructure.md](Infrastructure.md).

| | |
|---|---|
| Terraform | `>= 1.9` |
| Provider | `hashicorp/azurerm ~> 4.0`, exact versions pinned in `.terraform.lock.hcl` (committed) |
| Cloud | Azure for Students, region in the EU (GDPR) |
| State | Remote, in Azure Storage, locked during every run |

## 1. Two stacks

```mermaid
flowchart TB
    subgraph B["infra/bootstrap  (local state, applied once)"]
      SA[("Storage account<br/>container tfstate")]
      ID["Managed identity<br/>helpdesk-github-cd<br/>+ OIDC trust in GitHub"]
    end
    subgraph M["infra/  (main stack, remote state)"]
      RG["Resource group helpdesk-lab-rg<br/>+ GDPR policy"]
      NET["module network"]
      CMP["module compute"]
      PER["module persistence"]
      CIC["module cicd-access"]
    end
    M -- "state in" --> SA
    CIC -- "grants roles to" --> ID
```

| Stack | What it holds | State | How often |
|-------|---------------|-------|-----------|
| [infra/bootstrap](../infra/bootstrap) | Storage account for the main stack's state; the CD pipeline's identity and its OIDC trust | Local file (git-ignored). It can't keep its state in the storage account it creates. | Once per course |
| [infra/](../infra) (main) | Everything the app runs on, in one resource group | Remote (`azurerm` backend) | Every lab session; checked by CD on every deploy |

Keeping them apart means `terraform destroy` on the main stack (end of each lab session) removes
everything that costs money, while the state and the CD identity survive for next time.

## 2. Modules

The root module ([main.tf](../infra/main.tf)) creates the resource group and the GDPR policy, then
wires four modules together. Each module has `main.tf`, `variables.tf` and `outputs.tf`.

| Module | Creates | Inputs from | Outputs used by |
|--------|---------|-------------|-----------------|
| [network](../infra/modules/network) | VNet `10.20.0.0/16`, public and private subnets, route tables, NSGs | root | compute (`public_subnet_id`) |
| [compute](../infra/modules/compute) | Ubuntu 24.04 VM, static public IP, NIC, cloud-init | network | persistence (`vm_id`), root outputs |
| [persistence](../infra/modules/persistence) | Managed data disk, attached at LUN 0 | compute | root outputs |
| [cicd-access](../infra/modules/cicd-access) | Roles for the CD identity on the resource group | root (`cicd_principal_id`) | — |

Details worth knowing:

- `compute` has `depends_on = [module.network]`, so the NSG protects the subnet before the VM
  can be reached.
- `cicd-access` has `count = var.cicd_principal_id == null ? 0 : 1`: without CD configured, it
  creates nothing.
- The VM ignores changes to the image version (`ignore_changes`), so a new Ubuntu image doesn't
  make Terraform replace the VM.
- cloud-init (a template, [cloud-init.yaml.tftpl](../infra/modules/compute/cloud-init.yaml.tftpl))
  mounts the data disk, moves Docker's data there and installs Docker. It formats the disk only
  when it is blank.

## 3. Conventions

- **Names:** `<project>-<environment>-<thing>`, e.g. `helpdesk-lab-app-vm` (`local.name_prefix`).
- **Tags on every resource:** `project`, `environment`, `owner`, `managed-by = terraform`. The
  tag tells anyone in the Portal that hand changes will be reverted.
- **One resource group** for the whole lab, so it can be listed, costed and destroyed as one.
- **Inputs are validated** before anything reaches Azure:

| Variable | Rule |
|----------|------|
| `location` | Must be in `local.eu_regions` ([locals.tf](../infra/locals.tf)): GDPR |
| `admin_source_cidrs` | At least one valid CIDR, never `0.0.0.0/0` or `::/0`: SSH must not be open to the internet |
| `project` | 3–12 lowercase letters and digits (it ends up in a storage account name) |

## 4. State and locking

- The main stack's state is a blob in the bootstrap storage account. Its settings are in
  `backend.hcl` (git-ignored); `terraform init -backend-config=backend.hcl` reads them.
- **Locking:** the `azurerm` backend takes a lease on the blob during every `plan` and `apply`.
  A second run waits or fails with `Error acquiring the state lock`, so two runs can't corrupt
  the state. CD waits up to 5 minutes for the lock (`-lock-timeout=5m`).
- **Versioning** is on: every write keeps the previous version, so a broken state can be restored.
- **Access:** Azure AD only. Shared keys are disabled on the account, so there is no storage key
  that could leak.
- The state contains resource details and IPs, never app data. It stays in the EU region.

## 5. Daily workflow

```powershell
cd infra
az login
terraform init -backend-config=backend.hcl        # once per clone
terraform plan -out=lab.tfplan                    # review what will change
terraform apply lab.tfplan                        # apply exactly that plan
terraform output                                  # IP, URL, SSH command
terraform destroy                                 # end of the session: cost back to ~0
```

To change the infrastructure: edit the `.tf` files, `terraform fmt -recursive`, `plan`,
`apply`, then commit. Commit only after `apply`: if `main` has code that isn't applied yet,
the next CD run reports it as a difference and blocks the deploy ([CD.md §3](CD.md#3-reconciler-audit-job)).

## 6. Secrets and what's in git

| File | In git? | Why |
|------|---------|-----|
| `*.tf`, `*.tftpl`, `.terraform.lock.hcl` | Yes | The code and the exact provider versions |
| `terraform.tfvars.example`, `backend.hcl.example` | Yes | Templates with placeholder values |
| `terraform.tfvars`, `backend.hcl` | **No** | Subscription ID, your IP, your SSH key |
| `*.tfstate`, `*.tfplan`, `.terraform/` | **No** | State and plans can hold sensitive values |

No cloud credentials are in any file. Locally, Terraform uses your `az login` session. In CD it
uses a short-lived OIDC token ([CD.md §5](CD.md#5-secrets-management)).

## 7. Terraform in the pipelines

| Where | What | Needs Azure? |
|-------|------|--------------|
| CI, every push and PR ([CI.md](CI.md)) | `terraform fmt -check`, `init -backend=false`, `validate` on both stacks | No |
| CD, before every deploy ([CD.md](CD.md)) | `terraform plan -detailed-exitcode` against the real state: exit `0` deploys, `2` (drift) blocks or reconciles | Yes, read-only by default |

This makes the Reconciler pattern continuous: Terraform's desired state is compared with Azure's
observed state on every deploy, not only when someone remembers to run `plan`.

## 8. Troubleshooting

See [infra/README.md §8](../infra/README.md#8-troubleshooting) for errors when applying, and
[CD.md §9](CD.md#9-troubleshooting) for errors in the pipeline.
