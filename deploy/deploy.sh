#!/usr/bin/env bash
# Deploys one release of the Helpdesk stack on this server. CI runs it over SSH; you can too.
#
#   ./deploy.sh <version> <image-registry>
#   ./deploy.sh v1.2.0 ghcr.io/your-github-user
#
# Steps: check settings, back up the database, pull images, start and wait until healthy,
# record the release. If the new version does not become healthy it rolls back to the
# previous release. Settings come from .env (see .env.production.example).
# SKIP_PULL=1 uses images already on this machine (for local testing).
set -euo pipefail
cd "$(dirname "$0")"

VERSION="${1:-}"
REGISTRY="${2:-}"
COMPOSE=(docker compose -f docker-compose.prod.yml)

step() { printf '\n==> [%s] %s\n' "$1" "$2"; }
fail() {
	printf '\nDEPLOY FAILED: %s\n' "$1" >&2
	exit 1
}
# Reads one value from .env without executing it (values may contain shell characters).
setting() {
	local value
	value="$(grep -E "^$1=" .env | tail -n1 | cut -d= -f2- || true)"
	echo "${value:-$2}"
}

# --- 1. Check ------------------------------------------------------------------
step 1/5 "Check settings for ${VERSION:-?}"
[[ "$VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]] || fail "usage: ./deploy.sh <version> <image-registry> (version like v1.2.0)"
[[ "$REGISTRY" =~ ^[a-z0-9.-]+(:[0-9]+)?(/[a-z0-9._-]+)+$ ]] || fail "image registry must look like ghcr.io/owner (lowercase)"
[[ -f .env ]] || fail ".env not found in $(pwd). Copy .env.production.example to .env and fill it in."
for key in POSTGRES_PASSWORD SECRET_KEY; do
	[[ -n "$(setting "$key" "")" ]] || fail "$key is empty in .env"
done
command -v curl >/dev/null || fail "curl is required on the server"

WEB_PORT="$(setting WEB_PORT 80)"
DB_USER="$(setting POSTGRES_USER helpdesk)"
DB_NAME="$(setting POSTGRES_DB helpdesk)"
KEEP="$(setting BACKUPS_TO_KEEP 10)"
TIMEOUT="$(setting HEALTH_TIMEOUT 120)"
PREVIOUS="$(grep -E '^APP_VERSION=' .release 2>/dev/null | cut -d= -f2 || true)"
echo "Deploying $VERSION from $REGISTRY (currently running: ${PREVIOUS:-nothing})"

# Image registry and version are owned by deploy.sh: exported, they fill the compose file.
use_release() {
	export APP_VERSION="$1" IMAGE_REGISTRY="$2"
}

# --- 2. Back up ------------------------------------------------------------------
step 2/5 "Back up the database"
mkdir -p backups
use_release "${PREVIOUS:-$VERSION}" "$REGISTRY"
if [[ -n "$("${COMPOSE[@]}" ps -q db)" ]]; then
	backup="backups/helpdesk-$(date -u +%Y%m%dT%H%M%SZ)-before-$VERSION.sql.gz"
	"${COMPOSE[@]}" exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" | gzip >"$backup" || fail "database backup failed; nothing was changed"
	echo "Saved $backup ($(du -h "$backup" | cut -f1))"
	ls -1t backups/*.sql.gz | tail -n +"$((KEEP + 1))" | xargs -r rm --
else
	echo "No database running yet (first deploy): nothing to back up."
fi

# --- 3. Pull -----------------------------------------------------------------------
step 3/5 "Pull images $VERSION"
use_release "$VERSION" "$REGISTRY"
if [[ "${SKIP_PULL:-0}" == 1 ]]; then
	echo "SKIP_PULL=1: using local images."
else
	"${COMPOSE[@]}" pull api web || fail "could not pull images (is the release built and is this server logged in to the registry?)"
fi

# --- 4. Start and check ------------------------------------------------------------------------
start_and_wait() {
	"${COMPOSE[@]}" up -d --remove-orphans
	local deadline=$((SECONDS + TIMEOUT)) body
	while ((SECONDS < deadline)); do
		body="$(curl -fsS --max-time 5 "http://127.0.0.1:${WEB_PORT}/health" 2>/dev/null || true)"
		if [[ "$body" == *'"status":"ok"'* && "$body" == *"\"version\":\"$1\""* ]]; then
			echo "Healthy: $body"
			return 0
		fi
		sleep 3
	done
	return 1
}

step 4/5 "Start $VERSION and wait up to ${TIMEOUT}s for /health to report it (migrations run on start)"
if ! start_and_wait "$VERSION"; then
	echo "The new version did not become healthy. Last API logs:" >&2
	"${COMPOSE[@]}" logs --tail 40 api >&2 || true
	if [[ -n "$PREVIOUS" && "$PREVIOUS" != "$VERSION" ]]; then
		echo "Rolling back to $PREVIOUS" >&2
		use_release "$PREVIOUS" "$REGISTRY"
		start_and_wait "$PREVIOUS" || fail "rollback to $PREVIOUS is not healthy either: check the server now"
		fail "$VERSION was not healthy; $PREVIOUS is running again. If $VERSION changed the database, restore from backups/."
	fi
	fail "$VERSION was not healthy and there is no earlier release to roll back to"
fi

# --- 5. Record -------------------------------------------------------------------------
step 5/5 "Record the release and clean up"
printf 'APP_VERSION=%s\nIMAGE_REGISTRY=%s\nDEPLOYED_AT=%s\n' "$VERSION" "$REGISTRY" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >.release
docker image prune -f >/dev/null
printf '\nDEPLOYED %s (http://127.0.0.1:%s)\n' "$VERSION" "$WEB_PORT"
