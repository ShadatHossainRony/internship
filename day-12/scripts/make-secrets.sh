#!/usr/bin/env bash
# Creates the secret files that compose.yaml mounts. Files that already exist are kept.
# Run from anywhere: bash day-12/scripts/make-secrets.sh
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p -m 700 secrets

if [ ! -f secrets/db_password ]; then
  # Hex, so it fits into the database URL without escaping.
  openssl rand -hex 24 | tr -d '\n' > secrets/db_password
  rm -f secrets/database_url
fi

if [ ! -f secrets/database_url ]; then
  printf 'postgresql+psycopg://app:%s@db:5432/task_tracker_auth' "$(cat secrets/db_password)" \
    > secrets/database_url
fi

if [ ! -f secrets/jwt_secret_key ]; then
  openssl rand -base64 48 | tr -d '\n' > secrets/jwt_secret_key
fi

if [ ! -f secrets/gcs_signer.json ]; then
  # A throwaway service-account key: it only signs download URLs for the local emulator.
  python3 - <<'EOF'
import json, subprocess

key = subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, text=True, check=True).stdout
info = {
    "type": "service_account",
    "project_id": "local",
    "client_email": "local-signer@local.iam.gserviceaccount.com",
    "private_key": key,
    "token_uri": "https://oauth2.googleapis.com/token",
}
with open("secrets/gcs_signer.json", "w") as f:
    json.dump(info, f)
EOF
fi

# Readable by the containers' non-root users; the folder (700) keeps other local users out.
chmod 644 secrets/*
ls -l secrets
