#!/bin/sh
set -eu

cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
if [ "${VERIFY_DRY_RUN:-0}" = 1 ]; then
    printf '%s\n' '+ docker compose up and verify worker ping' \
        '+ python scripts/database_recovery.py backup' \
        '+ python scripts/database_recovery.py drill' \
        '+ pytest -m recovery' \
        '+ poetry run python scripts/smoke_test.py --wait' \
        '+ npm run test:e2e'
    exit 0
fi

export COMPOSE_PROJECT_NAME="procuresignal-verification-$(poetry run python -c 'import uuid; print(uuid.uuid4().hex[:12])')"
export AUTH_SECRET_KEY="$(poetry run python -c 'import secrets; print(secrets.token_hex(32))')"
export AUTH_COOKIE_INSECURE=true ENABLE_APSCHEDULER=false
export OPENAI_API_KEY= NEWSAPI_KEY= EU_FISMA_SANCTIONS_TOKEN= GDELT_ENABLED=false
export API_HOST_PORT="${VERIFY_API_PORT:-18000}" FRONTEND_HOST_PORT="${VERIFY_FRONTEND_PORT:-13002}"
export POSTGRES_HOST_PORT=0 REDIS_HOST_PORT=0 GRAFANA_HOST_PORT=0 PROMETHEUS_HOST_PORT=0
export GRAFANA_ADMIN_PASSWORD="$(poetry run python -c 'import secrets; print(secrets.token_hex(24))')"
export CORS_ALLOWED_ORIGINS="http://localhost:$FRONTEND_HOST_PORT"
export PLAYWRIGHT_BASE_URL="$CORS_ALLOWED_ORIGINS"
export API_URL="http://localhost:$API_HOST_PORT" WS_URL="ws://localhost:$API_HOST_PORT"

compose() {
    docker compose --env-file /dev/null -f docker-compose.yml "$@"
}

cleanup() {
    result=$?
    trap - EXIT
    if [ "$result" -ne 0 ]; then
        compose logs --no-color || printf 'Could not collect Compose logs.\n' >&2
    fi
    if ! compose down --volumes --rmi local; then
        printf 'Could not clean up Compose project %s.\n' "$COMPOSE_PROJECT_NAME" >&2
        if [ "$result" -eq 0 ]; then result=1; fi
    fi
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Beat and bootstrap are deliberately absent. No ingestion is scheduled.
compose up -d --wait --wait-timeout 180 postgres redis migrate api worker frontend prometheus grafana
compose exec -T worker celery -A worker.main inspect ping --timeout 15
compose exec -T -e GRAFANA_ADMIN_PASSWORD api python - <<'PYTHON'
import os
import time

import httpx

deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    try:
        dashboard = httpx.get(
            "http://grafana:3000/api/dashboards/uid/procuresignal-operations",
            auth=("admin", os.environ["GRAFANA_ADMIN_PASSWORD"]),
        )
        rules = httpx.get("http://prometheus:9090/api/v1/rules")
        if dashboard.is_success and rules.is_success:
            groups = rules.json()["data"]["groups"]
            if groups and dashboard.json()["dashboard"]["uid"] == "procuresignal-operations":
                print(f"Observability ready: dashboard provisioned, {len(groups)} rule groups loaded")
                break
    except httpx.RequestError:
        pass
    time.sleep(2)
else:
    raise SystemExit("Grafana dashboard or Prometheus rules did not become ready in 60 seconds")
PYTHON
compose exec -T api sh -ec '
    work=$(mktemp -d)
    trap '\''rm -rf "$work"'\'' EXIT
    python scripts/database_recovery.py backup --output "$work/verification.dump"
    python scripts/database_recovery.py drill --archive "$work/verification.dump"
'
compose run --rm --no-deps -T \
    -e TEST_DATABASE_URL=postgresql+asyncpg://procuresignal:procuresignal@postgres:5432/postgres \
    -e REQUIRE_POSTGRES=1 -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD/tests:/app/tests:ro" api pytest tests/postgres -m recovery --no-cov
poetry run python scripts/smoke_test.py --wait
(cd frontend && npm run test:e2e)
