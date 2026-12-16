# Cloud: Azure

How the Helpdesk SaaS uses the cloud: which provider and services, which service and deployment
models, how the NIST characteristics show up in what is actually built, and what it costs. For
the resources themselves, see [Infrastructure.md](Infrastructure.md).

## 1. Provider and account

| | |
|---|---|
| Provider | Microsoft Azure |
| Subscription | Azure for Students (limited credit, limited regions) |
| Region | One EU region, `westeurope` by default (GDPR, section 6) |
| Deployment model | **Public cloud** (NIST SP 800-145): shared Azure infrastructure, isolated per subscription |
| Provisioning | Terraform only ([Terraform.md](Terraform.md)); the Portal is used to observe, never to build |

## 2. Service models in use

We **provide** a SaaS (the Helpdesk, to tenant companies), and we **consume** cloud services at
every level:

| Model | Service | Used for |
|-------|---------|----------|
| **IaaS** | Azure Virtual Machines, Managed Disks, Virtual Network, NSGs, Public IP | Running the app: we manage everything from the OS up |
| **PaaS** | Azure Storage (blob) | Terraform remote state, with locking and versioning |
| **PaaS** | Microsoft Entra ID (Azure AD), Managed Identity, federated credentials | Passwordless sign-in for the CD pipeline (OIDC) |
| **PaaS** | Azure Policy | Enforcing the EU region (GDPR) |
| **PaaS** | Azure Resource Manager | The API Terraform and the CD pipeline talk to |
| **SaaS** | GitHub (repository, Actions, Container Registry) | Code, CI/CD, container images |
| **SaaS — ours** | Helpdesk SaaS | What tenants use |

**Why IaaS for the app, not PaaS** (App Service, Container Apps, Azure Database for PostgreSQL):
- The course asks to build and secure the infrastructure layer (network, NSGs, VM, disks), which
  PaaS hides.
- One small VM fits the student credit. A managed PostgreSQL server alone costs more than the VM.
- The same Docker images would run unchanged on Container Apps. The private subnet is reserved
  for a managed database, so the move to PaaS is prepared.

The price of IaaS is responsibility: OS patches, database backups and availability are ours.
[CD.md §7](CD.md#7-shared-responsibility-model) has the full shared responsibility table.

## 3. NIST SP 800-145 essential characteristics, as built

The [project definition](../readME.md) maps each characteristic to the design. This is where
each one stands in the code today:

| Characteristic | Implemented by | Status |
|----------------|----------------|--------|
| **On-demand self-service** | Companies sign themselves up (`POST /api/v1/auth/sign-up` creates the tenant and its admin). The infrastructure is created and destroyed on demand with `terraform apply` / `destroy`, without contacting anyone. | Done |
| **Broad network access** | Standard HTTP API and web app, reachable from any browser; bearer tokens for mobile clients and scripts | Done (HTTP; TLS pending, see [Infrastructure.md §6](Infrastructure.md#6-limits-of-this-design)) |
| **Resource pooling** | All tenants share one VM, one API and one database (Pool model), separated by `tenant_id`. The rate limit stops one tenant's traffic from starving the others ([RateLimit.md](RateLimit.md)). | Done |
| **Rapid elasticity** | Scaling up is one variable (`vm_size`) and one `apply`. There is no automatic scaling: a single VM can't scale out. | Partial: manual scale-up only |
| **Measured service** | Per-tenant usage counters (`GET /api/v1/tenant/usage`); Azure Cost Management for the infrastructure | Done |

## 4. Identity and access

No long-lived cloud credential exists anywhere:

| Who | Signs in with | Can do |
|-----|---------------|--------|
| A person (admin) | `az login` (browser, MFA as configured in Entra ID) | Whatever their Azure role allows; Terraform uses this session |
| CD pipeline | GitHub OIDC token → federated credential on managed identity `helpdesk-github-cd` | Read the resource group, read and lock the state, open its own temporary SSH rule. No subscription-wide role. ([CD.md §6](CD.md#6-least-privilege)) |
| The VM | Nothing | It has no Azure identity: a compromised VM can't call Azure APIs |

## 5. Cost

The lab is built to cost almost nothing when nobody is working on it:

| Resource | Billed | Approx. cost |
|----------|--------|--------------|
| VM `Standard_B1s` | Per hour while it exists | ~€8–10 / month if left running |
| OS disk 30 GB + data disk 16 GB (StandardSSD) | Per month while they exist | ~€3–4 / month |
| Static public IP (Standard) | Per hour while it exists | ~€3 / month |
| State storage account | Per GB stored | A few cents / month |
| GitHub Actions, GHCR | Free for public repositories | €0 |

These are list-price estimates for West Europe; check real numbers in **Cost Management → Cost
analysis**, and set a budget alert there (e.g. €5).

**Cost controls:**
- Everything billable is in one resource group, so `terraform destroy` stops all of it at once
  ([infra/README.md §6](../infra/README.md#6-teardown-verification)).
- The smallest VM size that runs the stack.
- No load balancer, NAT gateway or managed database, which each cost more than the VM.
- CD skips the deploy with a warning when the infrastructure has been destroyed, instead of
  failing or recreating it.

## 6. GDPR and data residency

The app stores personal data (names, e-mail addresses, ticket contents), so it all stays in the EU:

- Terraform refuses any region outside the EU list in [locals.tf](../infra/locals.tf).
- Azure Policy "Allowed locations" on the resource group makes Azure itself refuse any resource
  created elsewhere, even by hand.
- The Terraform state is in an EU region too. Container images hold code only, no personal data.

Details and evidence commands: [CD.md §8](CD.md#8-gdpr-eu-data-residency).

## 7. From lab to production

What would change for a real production service, roughly in order:

1. **TLS:** a domain and HTTPS, so `SESSION_COOKIE_SECURE=true` and `PROJECT_STATUS=production`.
2. **Managed database:** Azure Database for PostgreSQL (Flexible Server) in the private subnet,
   with automatic backups and point-in-time restore.
3. **High availability:** two VMs in a scale set behind a load balancer, or Azure Container Apps;
   Redis for shared rate-limit counters.
4. **Observability:** Azure Monitor / Log Analytics for logs and alerts.
5. **Secrets:** Azure Key Vault instead of the `.env` file on the VM.
