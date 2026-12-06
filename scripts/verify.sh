#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
groups='lint backend frontend audit containers system quick all'

run() {
    printf '+ %s\n' "$*"
    if [ "${VERIFY_DRY_RUN:-0}" != 1 ]; then
        "$@"
    fi
}

require_tools() {
    [ "${VERIFY_DRY_RUN:-0}" != 1 ] || return 0
    for tool do
        if ! command -v "$tool" >/dev/null 2>&1; then
            printf 'Required command not found: %s\n' "$tool" >&2
            exit 1
        fi
    done
}

lint() {
    require_tools poetry npm
    run poetry run python scripts/generate_privacy_docs.py --check
    run poetry run ruff check .
    run poetry run black --check .
    run poetry run mypy api worker shared
    run poetry run bandit -q -r api worker shared scripts -ll -ii
    run poetry run vulture api worker shared scripts --min-confidence 90
    run npm --prefix frontend run deadcode
    run npm --prefix frontend run duplicates
}

backend() (
    if [ "${VERIFY_DRY_RUN:-0}" != 1 ]; then
        if [ -z "${TEST_DATABASE_URL:-}" ] || [ -z "${REDIS_URL:-}" ]; then
            printf 'backend requires TEST_DATABASE_URL (pgvector PostgreSQL) and REDIS_URL (test Redis).\n' >&2
            exit 1
        fi
    fi
    require_tools poetry
    export TEST_REDIS_URL="${REDIS_URL:-}"
    unset REDIS_URL
    run env -u DATABASE_URL REQUIRE_POSTGRES=1 poetry run pytest tests/ \
        -m 'not recovery' --cov-report=term --cov-report=xml --cov-fail-under=85
    run poetry run python scripts/evaluate_search.py
)

frontend_checks() (
    require_tools npm
    cd frontend
    run npm run test:run
    run npm run typecheck
    run npm run lint
    if [ "$1" = full ]; then
        run npm run build
        run npm run verify:routes
    fi
)

audit() (
    require_tools poetry pip-audit python npm
    if [ "${VERIFY_DRY_RUN:-0}" = 1 ]; then
        work='<temporary directory>'
    else
        work=$(mktemp -d)
        trap 'rm -rf "$work"' EXIT
    fi
    run poetry export --with dev --without-hashes --format requirements.txt --output "$work/requirements.txt"
    run pip-audit --strict --requirement "$work/requirements.txt"
    run python scripts/audit_npm.py
)

containers() (
    require_tools docker
    run docker run --rm --entrypoint promtool \
        --volume "$ROOT/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
        --volume "$ROOT/docker/prometheus/alerts.yml:/etc/prometheus/alerts.yml:ro" \
        --volume "$ROOT/docker/prometheus/slo-rules.yml:/etc/prometheus/slo-rules.yml:ro" \
        prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
    run docker build --platform linux/amd64 -t procuresignal-api:verify -f Dockerfile.api .
    run docker build --platform linux/amd64 -t procuresignal-worker:verify -f Dockerfile.worker .
    run docker build -t procuresignal-frontend:verify frontend
    run docker run --rm --platform linux/amd64 --entrypoint uvicorn procuresignal-api:verify --help
    run docker run --rm --platform linux/amd64 --entrypoint celery procuresignal-worker:verify --help
    run docker run --rm --entrypoint sh procuresignal-frontend:verify -ec '
        npm run start &
        server=$!
        trap "kill $server 2>/dev/null" EXIT
        for attempt in $(seq 1 30); do
            if wget -q --spider http://127.0.0.1:3000/; then exit 0; fi
            kill -0 "$server"
            sleep 1
        done
        echo "Frontend did not become ready within 30 seconds" >&2
        exit 1'
)

system() {
    require_tools docker poetry npm
    if [ "${VERIFY_DRY_RUN:-0}" = 1 ]; then
        VERIFY_DRY_RUN=1 scripts/verify_system.sh
    else
        run scripts/verify_system.sh
    fi
}

quick() {
    lint
    frontend_checks quick
    run env -u DATABASE_URL -u TEST_DATABASE_URL -u TEST_REDIS_URL -u REDIS_URL REQUIRE_POSTGRES=0 poetry run pytest tests/ --no-cov -m 'not postgres'
}

case "${1:-}" in
    list) printf '%s\n' "$groups" | tr ' ' '\n' ;;
    lint) lint ;;
    backend) backend ;;
    frontend) frontend_checks full ;;
    audit) audit ;;
    containers) containers ;;
    system) system ;;
    quick) quick ;;
    all) lint; backend; frontend_checks full; audit; containers; system ;;
    *) printf 'Usage: %s {list|lint|backend|frontend|audit|containers|system|quick|all}\n' "$0" >&2; exit 2 ;;
esac
