#!/usr/bin/env bash
# Checks a running stack from the outside, the way a user reaches it. Leaves one test user and
# one file behind. Run: bash day-12/scripts/smoke-test.sh
set -euo pipefail
API=${API:-http://localhost:8000}
WEB=${WEB:-http://localhost:3000}
EMAIL="smoke-$(date +%s)@example.com"
PASSWORD="smoke-$(openssl rand -hex 12)"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

step() { echo "--- $*"; }
field() { python3 -c "import json, sys; print(json.load(sys.stdin)$1)"; }
status() { curl -s -o /dev/null -w '%{http_code}' "$1"; }
fail() { echo "FAILED: $*" >&2; exit 1; }

step "wait for the API and the web server (up to 60 s)"
curl -fsS --retry 30 --retry-delay 2 --retry-all-errors -o /dev/null "$API/health"
curl -fsS --retry 30 --retry-delay 2 --retry-all-errors -o /dev/null "$WEB/login"

step "health"
curl -fsS "$API/health"
echo

step "register and log in as $EMAIL"
curl -fsS -o /dev/null "$API/api/v1/auth/register" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"username\":\"smoke\",\"full_name\":\"Smoke Test\",\"password\":\"$PASSWORD\"}"
TOKEN=$(curl -fsS "$API/api/v1/auth/login" --data-urlencode "username=$EMAIL" \
  --data-urlencode "password=$PASSWORD" | field '["access_token"]')
AUTH="Authorization: Bearer $TOKEN"

step "upload a file"
printf 'smoke test for %s\n' "$EMAIL" > "$TMP/smoke.txt"
FILE_ID=$(curl -fsS "$API/api/v1/files" -H "$AUTH" -F "file=@$TMP/smoke.txt" | field '["id"]')
echo "file id $FILE_ID"

step "list it"
[ "$(curl -fsS "$API/api/v1/files" -H "$AUTH" | field '[0]["filename"]')" = smoke.txt ] \
  || fail "the new file is not in the list"

step "download it through a signed URL"
URL=$(curl -fsS "$API/api/v1/files/$FILE_ID/url" -H "$AUTH" | field '["url"]')
echo "${URL%%\?*}"
curl -fsS -o "$TMP/back.txt" "$URL"
cmp -s "$TMP/smoke.txt" "$TMP/back.txt" || fail "the download differs from the upload"

step "web: the login page, and the Proxy without a session"
[ "$(status "$WEB/login")" = 200 ] || fail "GET /login is not 200"
[ "$(status "$WEB/files")" = 307 ] || fail "GET /files without a cookie is not 307"

echo "smoke test passed"
