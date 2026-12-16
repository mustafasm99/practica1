# Infrastructure

What the Helpdesk SaaS runs on in production, and how a request travels through it. The
resources are created by Terraform ([Terraform.md](Terraform.md)) and the app is deployed onto
them by CD ([CD.md](CD.md)).

## 1. Overview

```mermaid
flowchart TB
    U(("Users<br/>browser / mobile"))
    A(("Admin IP"))
    GH["GitHub Actions<br/>(CD runner)"]
    subgraph AZ["Azure: resource group helpdesk-lab-rg (EU region)"]
      PIP["Static public IP"]
      subgraph VNET["VNet 10.20.0.0/16"]
        subgraph PUB["Public subnet 10.20.1.0/24 · NSG"]
          subgraph VM["Ubuntu 24.04 VM · Standard_B1s · Docker"]
            WEB["web<br/>nginx: React app + /api proxy<br/>:80 published"]
            API["api<br/>FastAPI + uvicorn<br/>:8000 internal"]
            DB[("db<br/>PostgreSQL 17<br/>:5432 internal")]
          end
        end
        subgraph PRIV["Private subnet 10.20.2.0/24 · NSG · no internet"]
          RES["reserved: managed database"]
        end
      end
      DISK[("Data disk 16 GB<br/>/srv/data")]
    end
    GHCR[("ghcr.io<br/>container images")]
    U -->|"HTTP :80"| PIP --> WEB
    A -->|"SSH :22"| PIP
    GH -.->|"SSH :22, own IP only,<br/>only during a deploy"| PIP
    WEB -->|"/api/*, /health"| API --> DB
    DB --- DISK
    VM -.->|"docker pull"| GHCR
```

## 2. Azure resources

All in one resource group, so the whole environment can be listed, costed and destroyed at once.

| Resource | Name | Configuration |
|----------|------|---------------|
| Resource group | `helpdesk-lab-rg` | EU region; Azure Policy "Allowed locations" limits it to that region |
| Virtual network | `helpdesk-lab-vnet` | `10.20.0.0/16` |
| Public subnet | `helpdesk-lab-public` | `10.20.1.0/24`; route `0.0.0.0/0 → Internet` |
| Private subnet | `helpdesk-lab-private` | `10.20.2.0/24`; route `0.0.0.0/0 → None`; default outbound access off |
| Virtual machine | `helpdesk-lab-app-vm` | Ubuntu 24.04 LTS, `Standard_B1s` (1 vCPU, 1 GiB), SSH keys only, 30 GB StandardSSD OS disk |
| Public IP | `helpdesk-lab-app-ip` | Static, Standard SKU |
| Data disk | `helpdesk-lab-data-disk` | 16 GB StandardSSD, mounted at `/srv/data` |
| NSGs | `helpdesk-lab-public-nsg`, `helpdesk-lab-private-nsg` | Section 4 |

Outside that group, in `helpdesk-tfstate-rg`: the Terraform state storage account and the CD
pipeline's managed identity. They survive `terraform destroy` of the lab.

## 3. What runs on the VM

cloud-init prepares the VM on first boot: it mounts the data disk, sets Docker's data root to
`/srv/data/docker`, installs Docker, and creates `/opt/helpdesk` for the `deploy` user. CD then
runs [deploy.sh](../deploy/deploy.sh), which starts [docker-compose.prod.yml](../deploy/docker-compose.prod.yml):

| Container | Image | Port | Role |
|-----------|-------|------|------|
| `web` | `ghcr.io/<owner>/helpdesk-web:<tag>` | **80, published** | nginx: serves the React build; proxies `/api/` and `/health` to the API |
| `api` | `ghcr.io/<owner>/helpdesk-api:<tag>` | 8000, not published | FastAPI on uvicorn. Runs the Alembic migrations on start. |
| `db` | `postgres:17-alpine` | 5432, not published | PostgreSQL; its volume is on the data disk |

Only nginx is reachable from outside. The browser sees one origin for the app and the API, so the
session cookie works without cross-site settings.

**Persistence:** Docker stores images and volumes on `/srv/data`, the managed data disk. The
database survives container replacement, a VM reboot, and even replacing the VM (the disk is a
separate resource). deploy.sh backs up the database before every deploy.

## 4. Network security

**Public subnet NSG**

| Priority | Rule | Source | Port | Action |
|----------|------|--------|------|--------|
| 100 | `allow-web` | Internet | 80, 443 | Allow |
| 110 | `allow-ssh-admin` | `admin_source_cidrs` only (never `0.0.0.0/0`, Terraform refuses it) | 22 | Allow |
| 120 | `cd-ssh-runner` | The CD runner's IP `/32`, **only during a deploy** | 22 | Allow |
| 4000 | `deny-all-inbound` | Any | Any | Deny |

**Private subnet NSG**

| Priority | Rule | Direction | Action |
|----------|------|-----------|--------|
| 100 | `allow-postgres-from-app`: 5432 from the public subnet | Inbound | Allow |
| 4000 | `deny-all-inbound` | Inbound | Deny |
| 4000 | `deny-internet-outbound` | Outbound | Deny |

On the VM itself: password login is disabled; CD connects as `deploy`, which has no password.

## 5. Path of a request

1. The browser sends `GET http://<public IP>/api/v1/tickets` with its session cookie.
2. The NSG allows port 80 from the Internet.
3. nginx (`web`) matches `/api/`. It sets `X-Forwarded-For` to the address it saw, overwriting
   anything the client sent, and proxies to `api:8000` on the Docker network.
4. The API's middleware runs in this order: request log → CORS → rate limit ([RateLimit.md](RateLimit.md))
   → CSRF origin check → route.
5. The route checks the session (SHA-256 of the token, looked up in PostgreSQL) and filters every
   query by the user's `tenant_id`.
6. The response goes back the same way.

## 6. Limits of this design

This is a deliberately small, single-VM environment, sized for a student budget:

| Limit | Consequence | What would fix it |
|-------|-------------|-------------------|
| One VM | A VM failure is an outage; a deploy has a few seconds of downtime | Two or more VMs (or a scale set) behind a load balancer, rolling deploys |
| Database on the VM | Patching, backups and failover are our job | Azure Database for PostgreSQL in the private subnet (reserved for it) |
| HTTP only | Traffic isn't encrypted; cookies can't be `Secure` | A domain and TLS on nginx (Let's Encrypt), or Application Gateway |
| Counters in memory | Rate limits and sign-in limits count per process | Redis (see [RateLimit.md §5](RateLimit.md#5-scaling-out-shared-counters)) |
| `Standard_B1s` (1 GiB RAM) | Little headroom for load tests | A larger size: one variable, `vm_size` |

The cloud side of these choices (service model, cost, GDPR) is in [Cloud.md](Cloud.md).
