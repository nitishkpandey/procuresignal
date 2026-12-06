# Repository audit

The quality gate runs Ruff, Black, MyPy, Bandit, Vulture, Knip, and JSCPD from `scripts/verify.sh lint`. Vulture uses 90% confidence. JSCPD checks application implementation with a 12-line, 80-token threshold. Migrations, fixtures, and generated outputs have separate purposes and are outside the clone scan.

| Finding | Evidence and decision |
| --- | --- |
| Old PostgreSQL init scripts | Compose, Dockerfiles, CI, and recovery commands had no mount, copy, or runtime invocation. The PostgreSQL image initializes password authentication for host connections. Removed the orphan scripts. |
| Tracked coverage XML | Pytest and CI generate their own coverage report, and no packaging or runtime entry point consumes `coverage 2.xml`. Removed it and ignored future copies. |
| Scheduler protocol parameter and signal scoring | APScheduler callers supply the trigger positionally. The protocol declares it positional-only. The sole call to `RiskScorer.score_signal` passed an entity list which was never read. Removed that argument and preserved calculation inputs. |
| Frontend exports and dependencies | Next routes, browser tests, unit tests, CSS imports, ESLint and package scripts were checked. Removed unused API wrappers and the direct FlatCompat dependency. Kept nested types and module helpers private. Tailwind is referenced by CSS and JSCPD by the package script. |
| Sign-out action | The UI previously cleared local display state while leaving the refresh session active. It now calls the existing logout endpoint. The browser test reloads after sign-out. |
| Duplicate privacy table rows, retrieval counters, and JSON provider parsing | Shared the table renderer, mapped counters, and safe-fetch parsing. Generated privacy files must remain byte-identical. Retrieval tests cover persistence, provider outcomes, and byte accounting. |
| Local infrastructure settings | Compose publishes on loopback, uses project-scoped containers, and exposes frontend/API host ports, CORS, and Grafana password as settings. Refresh cookies retain the secure default. Limits for payloads, redirects, and inference budgets remain application controls. |
| Expired dependency exceptions | Upgraded affected lockfile entries, removed the expired exception files, and verified strict audits against current advisory data. |

Runtime entry points are checked through application wiring and tests. They include FastAPI route decorators, Celery task registration, SQLAlchemy metadata, Alembic history, Next routes, and Python module CLIs.
