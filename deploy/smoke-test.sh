#!/usr/bin/env bash
# End-to-end check of a running stack through its public entry point (nginx):
# health, sign-up, tickets, tenant isolation and usage. Creates two throwaway companies.
#
#   bash smoke-test.sh http://localhost:8080
#
# CI runs it against the freshly built images; you can run it against a deployment too.
set -euo pipefail

BASE="${1:-http://localhost:8080}"
BASE="${BASE%/}"
RUN="smoke$(date +%s)$RANDOM"
PASSWORD="smoke test password $RANDOM"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

passed=0
ok() {
	passed=$((passed + 1))
	echo "  ok  $1"
}
fail() {
	echo "  FAIL $1" >&2
	exit 1
}

# request <name> <method> <path> [json]  -> sets STATUS and BODY; <name> keeps a cookie jar per user
request() {
	local args=(-sS -o "$WORK/body" -w '%{http_code}' -X "$2" -b "$WORK/$1.jar" -c "$WORK/$1.jar" -H "Origin: $BASE")
	[[ $# -ge 4 ]] && args+=(-H 'Content-Type: application/json' --data "$4")
	: >"$WORK/body" # 204 responses write no body
	STATUS="$(curl "${args[@]}" "$BASE$3")"
	BODY="$(cat "$WORK/body")"
}
expect() {
	[[ "$STATUS" == "$1" ]] || fail "$2: expected HTTP $1, got $STATUS: $BODY"
	ok "$2"
}
json_number() { sed -n "s/.*\"$1\":\([0-9]*\).*/\1/p" <<<"$BODY" | head -n1; }

echo "Smoke test against $BASE"

for attempt in $(seq 1 30); do
	request anon GET /health
	[[ "$STATUS" == 200 && "$BODY" == *'"status":"ok"'* ]] && break
	((attempt == 30)) && fail "/health never became ok (last: $STATUS $BODY)"
	sleep 2
done
ok "health: $BODY"

request alice POST /api/v1/auth/sign-up "{\"company_name\":\"Acme $RUN\",\"email\":\"alice.$RUN@example.com\",\"password\":\"$PASSWORD\",\"display_name\":\"Alice\"}"
expect 201 "company A registers"
request bob POST /api/v1/auth/sign-up "{\"company_name\":\"Globex $RUN\",\"email\":\"bob.$RUN@example.com\",\"password\":\"$PASSWORD\",\"display_name\":\"Bob\"}"
expect 201 "company B registers"

request alice POST /api/v1/tickets '{"subject":"Smoke test ticket","priority":"high"}'
expect 201 "A opens a ticket"
ticket="$(json_number id)"
[[ -n "$ticket" ]] || fail "ticket id missing in $BODY"

request alice PATCH "/api/v1/tickets/$ticket" '{"status":"closed"}'
expect 200 "A closes it"
[[ "$BODY" == *'"status":"closed"'* ]] || fail "status not saved: $BODY"

request bob GET "/api/v1/tickets/$ticket"
expect 404 "B cannot read A's ticket"
request bob GET /api/v1/tickets
expect 200 "B lists tickets"
[[ "$(json_number total)" == 0 ]] || fail "B sees A's tickets: $BODY"
ok "B's list is empty"

request alice GET /api/v1/tenant/usage
expect 200 "A reads usage"
[[ "$(json_number tickets_closed)" == 1 ]] || fail "usage not counted: $BODY"

request anon POST /api/v1/auth/sign-in '{"email":"nobody@example.com","password":"x"}'
expect 401 "wrong password is refused"

request alice POST /api/v1/auth/sign-out
expect 204 "A signs out"
request alice GET /api/v1/tickets
expect 401 "signed-out session is rejected"

request anon GET /tickets
expect 200 "web app serves client routes"

# A client must not escape the rate limit by inventing an X-Forwarded-For: two requests with
# different made-up addresses still count against the same (real) client.
remaining() { curl -sS -o /dev/null -D - -H "X-Forwarded-For: $1" "$BASE/api/v1/auth/me" | tr -d '\r' | sed -n 's/^x-ratelimit-remaining: *//Ip'; }
first="$(remaining 203.0.113.1)"
second="$(remaining 203.0.113.2)"
[[ -n "$first" && -n "$second" ]] || fail "API responses carry no X-RateLimit-Remaining header"
((second < first)) || fail "a forged X-Forwarded-For got a fresh rate limit ($first, then $second)"
ok "rate limit ignores forged X-Forwarded-For"

echo "Smoke test passed: $passed checks"
