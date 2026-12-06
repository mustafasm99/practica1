# Deploying the Helpdesk

Publishing a **GitHub release** deploys it to your Linux server automatically.

```mermaid
flowchart LR
    R["Publish release v1.2.0"] --> C["1. CI<br/>lint · tests · image smoke test"]
    C --> I["Images pushed to ghcr.io<br/>1.2.0 · 1.2 · v1.2.0 · latest"]
    I --> D["2. Deploy over SSH<br/>deploy.sh"]
    D --> U["Check public URL"]
```

On the server, [deploy.sh](deploy.sh) runs these steps:

1. **Check settings**: `.env` exists and has a database password and a secret key.
2. **Back up the database** into `backups/`, keeping the last `BACKUPS_TO_KEEP`.
3. **Pull** the release's API and web images.
4. **Start** the release (database migrations run on start) and wait until `/health`
   reports the new version. If it doesn't within `HEALTH_TIMEOUT`, **roll back**
   to the previous release and fail the GitHub job.
5. **Record** the release in `.release` and remove unused images.

| File | Where | What |
|------|-------|------|
| [.github/workflows/release.yml](../.github/workflows/release.yml) | GitHub | The pipeline above |
| [docker-compose.prod.yml](docker-compose.prod.yml) | Server (copied on every deploy) | PostgreSQL + API + web. Only the web port is published. |
| [deploy.sh](deploy.sh) | Server (copied on every deploy) | The deploy steps |
| [.env.production.example](.env.production.example) | Server, as `.env` | All production settings. You create `.env` once; CI never changes it. |

## One-time setup

### 1. Prepare the server

You need any Linux machine with Docker, for example an Azure VM, AWS EC2 or DigitalOcean droplet.

```bash
# Docker Engine + Compose plugin, and curl
curl -fsSL https://get.docker.com | sh
sudo apt-get install -y curl

# A user for deployments that can run Docker
sudo adduser --disabled-password --gecos "" deploy
sudo usermod -aG docker deploy

# The deploy folder
sudo mkdir -p /opt/helpdesk && sudo chown deploy:deploy /opt/helpdesk
```

Open the web port (80, or `WEB_PORT`) in the firewall or cloud security group.
Don't open 8000 or 5432: the API and database aren't published.

### 2. Create an SSH key for GitHub Actions

On your own computer:

```bash
ssh-keygen -t ed25519 -f helpdesk_deploy -N "" -C "github-actions-deploy"
ssh-copy-id -i helpdesk_deploy.pub deploy@YOUR_SERVER     # or append it to ~deploy/.ssh/authorized_keys
ssh-keyscan -p 22 YOUR_SERVER > known_hosts.txt            # the server's identity, so CI can verify it
```

### 3. Create the production `.env` on the server

Copy [.env.production.example](.env.production.example) to the server as `/opt/helpdesk/.env`
(the first deploy also uploads the example next to it), then fill it in:

```bash
cd /opt/helpdesk
cp .env.production.example .env
chmod 600 .env
nano .env        # set POSTGRES_PASSWORD, SECRET_KEY, CORS_ORIGINS, ADMIN_EMAILS
```

`openssl rand -base64 48` gives a good `SECRET_KEY`. `openssl rand -base64 32` gives a good database password.

**HTTPS:** with `PROJECT_STATUS=production` the session cookie is HTTPS-only.
You have two options:

- Put the server behind HTTPS (a domain with Caddy or Cloudflare in front of `WEB_PORT`).
- For a plain-HTTP demo, set `PROJECT_STATUS=development` and `SESSION_COOKIE_SECURE=false`.
  Otherwise nobody can sign in.

### 4. Configure GitHub

Go to **Settings → Environments → New environment** and name it `production`. Then add:

| Kind | Name | Value |
|------|------|-------|
| Secret | `DEPLOY_HOST` | Server IP or host name |
| Secret | `DEPLOY_USER` | `deploy` |
| Secret | `DEPLOY_SSH_KEY` | Contents of `helpdesk_deploy` (the **private** key) |
| Secret | `DEPLOY_KNOWN_HOSTS` | Contents of `known_hosts.txt` |
| Variable | `DEPLOY_PATH` | Optional, default `/opt/helpdesk` |
| Variable | `DEPLOY_PORT` | Optional SSH port, default `22` |
| Variable | `APP_URL` | Optional, e.g. `https://helpdesk.example.com`. Checked after deploy and shown on the run. |

Optional: under the environment's **Deployment protection rules**, add yourself as a
**required reviewer** to approve each deploy before it runs.

The images are pushed to `ghcr.io/<your-github-user>/helpdesk-api` and `helpdesk-web`.
The server pulls them with the workflow's own short-lived token, so it needs no registry password.

## Releasing

1. Merge your work into `main` (CI must pass).
2. On GitHub: **Releases → Draft a new release → Choose a tag**. Type a new tag such as
   `v1.0.0`, target `main`, then **Publish release**.
3. Watch **Actions → Release**. The run summary shows the deployed version.

Pre-releases deploy too, but don't move the `latest` image tag.

## Rolling back or redeploying

The script rolls back by itself when a new version doesn't become healthy.

To go back to an earlier release on purpose: **Actions → Release → Run workflow**, then enter
its tag (for example `v1.0.0`). This skips the build and deploys the existing images.

Rolling back the code doesn't undo database migrations. If a release changed the database,
restore the backup taken before it:

```bash
cd /opt/helpdesk
gunzip -c backups/helpdesk-<time>-before-v1.1.0.sql.gz \
  | docker compose -f docker-compose.prod.yml exec -T db psql -U helpdesk -d helpdesk
```

(`docker compose` commands here need `APP_VERSION` and `IMAGE_REGISTRY` set. Run
`set -a; . ./.release; set +a` first.)

## Deploying by hand

Everything CI does can be run on the server:

```bash
cd /opt/helpdesk
docker login ghcr.io          # only if the images are private
bash deploy.sh v1.2.0 ghcr.io/<your-github-user>
```

`SKIP_PULL=1 bash deploy.sh ...` uses images already on the machine, which is useful for testing.
