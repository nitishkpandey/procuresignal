# Contributing to ProcureSignal

Use Python 3.11, Poetry 2.2.1, and Node.js 24. Install the committed dependency sets from the repository root.

```bash
poetry install --no-interaction
npm --prefix frontend ci
```

Run `scripts/verify.sh quick` before opening a pull request. Run `scripts/verify.sh all` for release verification. CI calls the same groups after installing their prerequisites.

| Group | Checks and prerequisites |
| --- | --- |
| `lint` | Generated privacy records, Python formatting, static typing, source security, dead code, and duplicate implementations |
| `backend` | Pytest with an 85% coverage floor, migrations and pgvector tests, shared Redis behavior, and the lexical relevance floor. Set `TEST_DATABASE_URL` to an isolated PostgreSQL server with pgvector and permission to create temporary databases. Set `REDIS_URL` to an isolated Redis test instance. |
| `frontend` | Vitest, TypeScript, ESLint, and both production builders |
| `audit` | Strict dependency audits. Install `poetry-plugin-export` and `pip-audit` and ensure registries are reachable. |
| `containers` | Docker image builds, startup commands, and Prometheus configuration validation |
| `system` | Fresh Docker Compose project, backup and recovery drill, worker ping, authenticated REST/WebSocket smoke checks, observability provisioning, and Chromium. Install the browser with `cd frontend && npx playwright install chromium`. |
| `quick` | Static gates, frontend tests, and service-independent Python tests |
| `all` | All six verification groups above |

The system group does its own migration and removes its isolated volumes at exit. It uses localhost ports 18000 and 13002 by default. Override them with `VERIFY_API_PORT` and `VERIFY_FRONTEND_PORT` if needed.

Use focused commits and include the verification result in the pull request. Add a regression test when changing an externally visible contract or fixing a defect. See [production readiness](docs/production-readiness.md) for release gates and owner decisions.
