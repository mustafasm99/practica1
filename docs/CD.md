# Hito 4: Continuous deployment, security and GDPR

Every push to `main` that passes CI is deployed automatically to the Azure infrastructure of
Hito 3 ([infra/](../infra)). Before each deploy, the pipeline checks that Azure still matches
the Terraform code (Reconciler audit).

```mermaid
flowchart LR
    P["push to main"] --> CI["CI<br/>lint · tests · images"]
    CI -->|"success<br/>ghcr.io/…:sha-1a2b3c4"| A
    R["GitHub release v1.2.0"] --> CI2["CI (release)"] --> A
    subgraph CD["cd.yml"]
      A["1. Reconciler audit<br/>terraform plan -detailed-exitcode"]
      A -->|"0: in sync"| D["2. Deploy<br/>SSH → deploy.sh"]
      A -->|"2: drift"| B{"DRIFT_POLICY"}
      B -->|block| X["Deploy blocked ✗"]
      B -->|reconcile| AP["terraform apply<br/>re-plan = 0"] --> D
    end
    D --> V["Check http://VM/health<br/>reports the new version"]
```

| File | What |
|------|------|
| [.github/workflows/cd.yml](../.github/workflows/cd.yml) | The CD workflow: `audit` job, then `deploy` job |
| [.github/workflows/release.yml](../.github/workflows/release.yml) | A GitHub release runs CI, then `cd.yml` with the release tag |
| [infra/modules/cicd-access](../infra/modules/cicd-access) | Least-privilege permissions of the pipeline's Azure identity |
| [infra/bootstrap/main.tf](../infra/bootstrap/main.tf) | The pipeline's Azure identity and its OIDC trust in GitHub |
| [infra/locals.tf](../infra/locals.tf), [infra/main.tf](../infra/main.tf) | GDPR: EU-only regions, Azure Policy "Allowed locations" |
| [deploy/deploy.sh](../deploy/deploy.sh) | Runs on the VM: backup, pull, replace, health check, rollback |

## 1. Triggers

| Event | What is deployed | Deploy files from |
|-------|------------------|-------------------|
| CI succeeds for a **push to `main`** (`workflow_run`) | Images `sha-<7 chars of the commit>`, which CI just published | That commit |
| **Release published** (release.yml → `workflow_call`) | Images tagged with the release, e.g. `v1.2.0` | The release tag |
| **Run workflow** by hand (`workflow_dispatch`) on CD or Release | Any existing tag: rollback or redeploy | The tag (or the chosen branch for `sha-…`) |

CI runs for pull requests never deploy. Only one deploy runs at a time (`concurrency: deploy-production`).
A deploy that is already running is never cancelled halfway.

## 2. Update strategy: immutable images, replaced behind a health check

- **Immutable artifacts.** Each image tag (`sha-1a2b3c4`, `v1.2.0`) is built once by CI, tested,
  and never rebuilt or overwritten. The VM runs exactly the image that passed the tests, and
  any earlier version can be deployed again by its tag.
- **Replacement with a health gate.** [deploy.sh](../deploy/deploy.sh) backs up the database,
  then pulls the new images *before* touching the running ones. It replaces the containers
  and waits until `/health` reports the new version.
- **Automatic rollback.** If the new version isn't healthy within `HEALTH_TIMEOUT`, deploy.sh
  starts the previous release again and the job fails.
- The pipeline then checks from outside that `http://<VM>/health` reports the new version and
  that the web app answers.

There is a single VM, so while the containers are replaced the app is unavailable for a few
seconds. Zero downtime would need a second VM behind a load balancer for a rolling update;
that was left out to stay within the student budget.

## 3. Reconciler audit job

The `audit` job runs `terraform plan -detailed-exitcode` with the same code and remote state
as Hito 3. The state is locked while the plan runs (`-lock-timeout=5m`).

| Exit code | Meaning | What CD does |
|-----------|---------|--------------|
| `0` | Azure matches the code | Deploys |
| `2` | Differences: a manual change in the Portal (drift), or Terraform code not applied yet | `DRIFT_POLICY=block` (default): **fails, deploy blocked**. The job summary lists every resource that differs, and the ones changed outside Terraform.<br/>`DRIFT_POLICY=reconcile`: `terraform apply` of exactly that plan, then a new plan must return `0`, then deploys. |
| `2`, and the resource group would be created | The infrastructure doesn't exist (destroyed after the lab session) | After a push: a warning, nothing deployed. Release or manual run: fails. |
| `1` | Error (sign-in, state, syntax) | Fails |

Changes to outputs only are not drift.

**Why `block` is the default:**
- Applying drift automatically needs far broader permissions (Contributor).
- It could undo an emergency fix someone made in the Portal.
- Blocking makes a person look at the change first.

Use `reconcile` to demonstrate the full Reconciler loop. It needs `cicd_can_reconcile = true` (section 6).

**Experiment (evidence for the report):**
1. Change the source of the `allow-ssh-admin` rule to **Any** in the Portal, as in Hito 3 §5.2.
2. Push any commit to `main`.
3. The CD run fails at **1. Reconciler audit**, and the summary shows `update module.network.azurerm_network_security_group.public`.
4. Run `terraform apply` in `infra/`, or set `DRIFT_POLICY=reconcile`.
5. **Re-run** the workflow. It deploys.

## 4. Setup (once)

Prerequisites: the Hito 3 infrastructure works ([infra/README.md](../infra/README.md)), and the
Azure CLI is signed in as the subscription owner.

### 4.1 The pipeline's Azure identity (bootstrap)

```powershell
cd infra/bootstrap
terraform apply -var "subscription_id=$(az account show --query id -o tsv)" -var "github_repository=OWNER/REPO"
terraform output github_client_id      # GitHub secret AZURE_CLIENT_ID
terraform output github_tenant_id      # GitHub secret AZURE_TENANT_ID
terraform output cicd_principal_id     # for terraform.tfvars below
```

This creates the managed identity `helpdesk-github-cd`. Its **federated credential** trusts
GitHub's OIDC tokens only for subject `repo:OWNER/REPO:environment:production`. Another
repository, a fork, or a job outside the `production` environment can't sign in as it.

### 4.2 A key pair for the VM

```bash
ssh-keygen -t ed25519 -f helpdesk_deploy -N "" -C "github-actions-deploy"
```

The public half goes into `terraform.tfvars` (`ssh_public_key`). The private half goes into the
`DEPLOY_SSH_KEY` secret. Never commit either file.

### 4.3 Grant the permissions (main stack)

In `infra/terraform.tfvars` (see [terraform.tfvars.example](../infra/terraform.tfvars.example)):

```hcl
ssh_public_key     = "ssh-ed25519 AAAA… github-actions-deploy"
cicd_principal_id  = "<cicd_principal_id from 4.1>"
cicd_can_reconcile = false
```

```powershell
cd infra
terraform apply
```

### 4.4 GitHub

**Settings → Environments → New environment → `production`.** Under **Deployment branches and
tags**, allow `main` and tags `v*`. Optionally, add yourself as a **required reviewer**.

Then add these to the environment:

| Kind | Name | Value |
|------|------|-------|
| Secret | `AZURE_CLIENT_ID` | `github_client_id` from 4.1 |
| Secret | `AZURE_TENANT_ID` | `github_tenant_id` from 4.1 |
| Secret | `AZURE_SUBSCRIPTION_ID` | `az account show --query id -o tsv` |
| Secret | `TERRAFORM_TFVARS` | Whole contents of `infra/terraform.tfvars` |
| Secret | `TERRAFORM_BACKEND_HCL` | Whole contents of `infra/backend.hcl` |
| Secret | `DEPLOY_SSH_KEY` | Contents of `helpdesk_deploy` (the **private** key) |
| Secret | `PRODUCTION_ENV` | Contents of the production `.env` ([.env.production.example](../deploy/.env.production.example)). For plain HTTP, set `PROJECT_STATUS=development` and `SESSION_COOKIE_SECURE=false`. |
| Variable | `DRIFT_POLICY` | Optional: `block` (default) or `reconcile` |
| Variable | `DEPLOY_PATH` / `DEPLOY_USER` | Optional: `/opt/helpdesk` / `deploy` |

`gh` can set them from the files, without copying values by hand:

```bash
gh secret set TERRAFORM_TFVARS      --env production < infra/terraform.tfvars
gh secret set TERRAFORM_BACKEND_HCL --env production < infra/backend.hcl
gh secret set DEPLOY_SSH_KEY        --env production < helpdesk_deploy
gh secret set PRODUCTION_ENV        --env production < production.env
```

The old secrets `DEPLOY_HOST` and `DEPLOY_KNOWN_HOSTS` are no longer needed. CD takes the IP from
the Terraform state, and the host key from Azure.

### 4.5 Try it

**Actions → CD → Run workflow**, version `sha-<7 chars of a commit on main>`. Or push to `main`.
Until the secrets exist, a push only produces a warning that CD isn't configured.

## 5. Secrets management

| Secret | Stored in | Notes |
|--------|-----------|-------|
| Azure credentials | **Nowhere** | OIDC. GitHub gives each job a signed token, valid for minutes, and Azure exchanges it for an access token. There is no client secret or password that could leak or need rotating. `AZURE_*` are only identifiers; they are secrets so they are masked in logs. |
| SSH private key | GitHub Secret `DEPLOY_SSH_KEY` | Written to the runner with mode 600 and deleted at the end of the job, even on failure |
| App settings (`POSTGRES_PASSWORD`, `SECRET_KEY`…) | GitHub Secret `PRODUCTION_ENV` | Uploaded to the VM as `.env`, mode 600 (`umask 077`), replaced atomically |
| Terraform variables and backend | GitHub Secrets `TERRAFORM_TFVARS`, `TERRAFORM_BACKEND_HCL` | Written with `umask 077`, deleted when the job ends |
| GHCR pull token | Not stored | The job's own `GITHUB_TOKEN` (read-only on packages, expires with the job). `docker logout` runs right after the pull. |
| Terraform state | Azure Storage (EU) | Azure AD access only (shared keys off), versioned, never in git |

In git: only `*.example` files. `.gitignore` excludes `terraform.tfvars`, `backend.hcl`, `*.tfstate`,
`*.tfplan` and `deploy/.env`. GitHub masks every secret value if it ever appears in a log.

**SSH exposure:** port 22 normally accepts only the admin IP. During a deploy, CD adds the rule
`cd-ssh-runner` for the runner's own IP (`/32`) only. It removes the rule in a step that runs even
when the deploy fails, and checks that it's gone. The VM's SSH host key is read through the
authenticated Azure API (`az vm run-command`) and pinned in `known_hosts`. So the runner never
trusts whatever happens to answer on port 22 (no `StrictHostKeyChecking=no`).

## 6. Least privilege

**Azure identity** `helpdesk-github-cd` (the pipeline):

| Scope | Role | Permissions | Why |
|-------|------|-------------|-----|
| Resource group `helpdesk-lab-rg` | Reader | `*/read` | `terraform plan` reads every resource to compare it with the code |
| Resource group `helpdesk-lab-rg` | Custom `helpdesk-lab-cd-deployer` | `networkSecurityGroups/read`, `securityRules/read/write/delete`, `virtualMachines/read`, `virtualMachines/runCommand/action` | Open and close the temporary SSH rule; read the VM's host key |
| Container `tfstate` (not the whole storage account) | Storage Blob Data Contributor | Read/write blobs, take leases | Read the state and lock it during the plan |
| Storage account (state) | Reader | Metadata only (no keys; shared keys are disabled anyway) | `terraform init` locates the account |
| Resource group `helpdesk-lab-rg` | Contributor, **only if** `cicd_can_reconcile = true` | Manage resources in that group | `DRIFT_POLICY=reconcile` applies Terraform |

The identity has **no** subscription-level role. It can't create or delete VMs, disks or networks,
or touch anything outside these scopes. Even Contributor can't change role assignments or the
GDPR policy: drift there always needs a person. Only GitHub jobs of this repository that run in
the `production` environment can sign in as it.

**GitHub token** (`GITHUB_TOKEN`), per job:

| Workflow / job | Permissions |
|----------------|-------------|
| CI (all jobs) | `contents: read`; `packages: write` only when publishing images |
| CD `audit` | `contents: read`, `id-token: write` |
| CD `deploy` | `contents: read`, `id-token: write`, `packages: read` |

**On the VM:**
- CD connects as `deploy`, which uses Docker but has no password.
- Only key login is allowed.
- The database and API ports are not published; only port 80 is.

Check the identity's roles:

```bash
az role assignment list --assignee <cicd_principal_id> --all -o table
az identity federated-credential list -g helpdesk-tfstate-rg --identity-name helpdesk-github-cd -o table
```

## 7. Shared responsibility model

| Area | Microsoft Azure | GitHub | This project |
|------|-----------------|--------|--------------|
| Physical datacenter, hardware, hypervisor | ✔ | | |
| Network fabric, DDoS basic protection | ✔ | | |
| Region and data residency | Keeps data in the chosen region | | **Chooses an EU region and enforces it (section 8)** |
| Identity platform (Azure AD, OIDC tokens) | ✔ | ✔ issues the job tokens | **Trust rules (federated credential) and role scopes** |
| Runner machines, secret storage and masking | | ✔ | **Which secrets exist, who can read them (environment)** |
| VM operating system and its patches | | | **✔** (IaaS: Ubuntu updates are ours) |
| Network rules (NSGs, SSH exposure) | | | **✔** least-privilege rules, temporary CD rule |
| Containers, app code, dependencies | | | **✔** CI lint, tests, image smoke test |
| Data: PostgreSQL, backups, encryption keys | Encrypts managed disks at rest by default | | **✔** backups before each deploy, `.env` secrets, session cookie settings |
| Personal data processing (GDPR controller) | Processor | Processor (code, images) | **Controller** |

A VM is IaaS, so we own the most: everything from the operating system up. A managed database
(PaaS) would move patching and backups to Azure. The private subnet is reserved for that.

## 8. GDPR: EU data residency

The app stores personal data: names and e-mail addresses of users and agents, and ticket
contents. All of it stays in the EU:

| Data | Where | Region |
|------|-------|--------|
| PostgreSQL data and backups | Managed data disk of the VM (`/srv/data`) | `var.location`, EU |
| Terraform state (resource details, IPs) | Storage account in `helpdesk-tfstate-rg` | `location` of bootstrap, EU |
| Container images | GHCR | Code only: no personal data |
| CI test data | Throwaway containers on the runner | Synthetic, deleted with the runner |

The pipeline checks only `/health` and `/` in production. It never creates test users or tickets there.

**Enforced in three layers:**
1. **Terraform** refuses any region outside the EU list in [infra/locals.tf](../infra/locals.tf):
   both the main stack (`variable "location"`) and the bootstrap.
2. **Azure Policy** "Allowed locations" is assigned to the resource group by Terraform
   (`azurerm_resource_group_policy_assignment.eu_only`). Azure itself refuses any resource
   outside the chosen region, including one created by hand in the Portal.
3. **CD** prints the region of the infrastructure it deploys to in every run summary.

The list includes EU member states only. Norway, Switzerland and the UK have adequacy
decisions, but they are left out to keep the rule simple. Azure for Students may allow only some
regions (see the infra README, Troubleshooting): pick one that is in both lists.

**Evidence for the report:**

```powershell
cd infra
terraform output location                                                   # e.g. "westeurope"
az resource list -g helpdesk-lab-rg --query "[].{name:name, type:type, location:location}" -o table
az policy assignment list -g helpdesk-lab-rg --query "[].{policy:displayName, allowed:parameters.listOfAllowedLocations.value}" -o json

# The policy at work: Azure refuses a resource outside the EU region (RequestDisallowedByPolicy)
az network public-ip create -g helpdesk-lab-rg -n gdpr-test -l eastus

# The Terraform validation at work: plan refuses a US region before touching Azure
terraform plan -var location=eastus          # Error: Invalid value for variable ... GDPR
```

Screenshots:
- **Policy → Assignments**, showing "GDPR: resources only in … (EU)".
- The resource group's **Overview**, with the location.
- A CD run summary showing "Region (GDPR, EU)".

## 9. Troubleshooting

| Problem | Fix |
|---------|-----|
| `AADSTS700213: No matching federated identity record` | The error shows the subject GitHub sent. If it has IDs (`repo:owner@123/repo@456:environment:production`), GitHub uses the newer subject format for your account: apply the bootstrap again with `-var "github_oidc_subject=<that exact subject>"`. Otherwise the job isn't in the `production` environment, or `github_repository` doesn't match `OWNER/REPO` exactly (case matters). |
| `AuthorizationFailed` in the audit | `cicd_principal_id` is missing from `terraform.tfvars`, or `terraform apply` hasn't run since. Role assignments take 1–2 minutes to apply. |
| `403 AuthorizationPermissionMismatch` on `terraform init` | The bootstrap wasn't applied with `github_repository`, or the role is still propagating |
| Audit blocked, but nobody changed anything | Terraform code changed on `main` and wasn't applied yet. Run `terraform apply` in `infra/`. |
| `Deployment is not allowed` for a release | Allow tags `v*` in the `production` environment's deployment branches |
| SSH times out | The NSG rule takes a few seconds; the job retries for 1 minute. Check that `allow-ssh-admin` (110) and `deny-all-inbound` (4000) don't overlap priority 120. |
| Deploy works but nobody can sign in | Plain HTTP with secure cookies: set `SESSION_COOKIE_SECURE=false` in `PRODUCTION_ENV` (see [deploy/README.md](../deploy/README.md)) |
| Rule `cd-ssh-runner` left behind (runner killed) | `az network nsg rule delete -g helpdesk-lab-rg --nsg-name helpdesk-lab-public-nsg -n cd-ssh-runner`. The next audit also reports it as drift. |
