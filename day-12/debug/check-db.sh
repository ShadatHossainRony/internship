#!/bin/sh
# Run inside the API container: docker compose run --rm --no-deps -T api sh < debug/check-db.sh
echo "env DATABASE_URL:    ${DATABASE_URL:-<not set>}"
echo "secret database_url: $(sed 's/:[^:@]*@/:***@/' /run/secrets/database_url)"
getent hosts localhost db
python - <<'EOF'
import socket

for host in ("localhost", "db"):
    try:
        socket.create_connection((host, 5432), timeout=2).close()
        print(f"{host}:5432 reachable")
    except OSError as error:
        print(f"{host}:5432 {error!r}")
EOF
