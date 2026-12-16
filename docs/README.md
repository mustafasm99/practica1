# Documentation

| Document | What it covers |
|----------|----------------|
| [Cloud.md](Cloud.md) | Azure: service and deployment models, NIST characteristics as built, identity, cost, GDPR |
| [Infrastructure.md](Infrastructure.md) | What runs where: Azure resources, containers on the VM, network rules, path of a request, limits |
| [Terraform.md](Terraform.md) | How the infrastructure code is organised: stacks, modules, state and locking, workflow |
| [CI.md](CI.md) | Continuous integration: lint, tests, image build and end-to-end smoke test |
| [CD.md](CD.md) | Continuous deployment: drift audit, deploy, rollback, secrets, least privilege, GDPR |
| [RateLimit.md](RateLimit.md) | API rate limiting: how it works, settings, client IP trust, scaling out, and how to load test it (Locust) |

Also: [project definition](../readME.md) · [infra setup and Reconciler experiment](../infra/README.md) · [deploying by hand](../deploy/README.md)

```mermaid
flowchart LR
    code["Code"] --> CI["CI.md"] --> CD["CD.md"] --> infra["Infrastructure.md"]
    TF["Terraform.md"] --> infra
    infra --> cloud["Cloud.md"]
    RL["RateLimit.md"] -.-> infra
```
