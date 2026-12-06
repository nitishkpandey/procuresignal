"""Exercise the same verification entry point used by GitHub Actions."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_verify(*args: str, **environment: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(ROOT / "scripts/verify.sh"), *args],
        cwd=ROOT.parent,
        env={**os.environ, "VERIFY_DRY_RUN": "0", **environment},
        capture_output=True,
        text=True,
        check=False,
    )


def test_lists_supported_groups() -> None:
    result = run_verify("list")
    assert result.returncode == 0
    assert set(result.stdout.split()) == {
        "lint",
        "backend",
        "frontend",
        "audit",
        "containers",
        "system",
        "quick",
        "all",
    }


def test_unknown_group_reports_usage() -> None:
    result = run_verify("unknown")
    assert result.returncode == 2
    assert "Usage:" in result.stderr


def test_backend_requires_explicit_service_configuration() -> None:
    result = run_verify("backend", TEST_DATABASE_URL="", REDIS_URL="")
    assert result.returncode != 0
    assert "TEST_DATABASE_URL" in result.stderr
    assert "REDIS_URL" in result.stderr


def test_release_verifier_selects_each_gate_once() -> None:
    result = run_verify("all", VERIFY_DRY_RUN="1")
    assert result.returncode == 0, result.stderr
    for gate in (
        "generate_privacy_docs.py --check",
        "ruff check .",
        "black --check .",
        "mypy api worker shared",
        "bandit",
        "REQUIRE_POSTGRES=1 poetry run pytest tests/",
        "--cov-fail-under=85",
        "vulture",
        "npm --prefix frontend run deadcode",
        "npm --prefix frontend run duplicates",
        "evaluate_search.py",
        "npm run test:run",
        "npm run typecheck",
        "npm run lint",
        "npm run build",
        "npm run verify:routes",
        "pip-audit --strict",
        "scripts/audit_npm.py",
        "promtool",
        "docker build --platform linux/amd64 -t procuresignal-api:verify",
        "docker build --platform linux/amd64 -t procuresignal-worker:verify",
        "docker build -t procuresignal-frontend:verify",
        "database_recovery.py drill",
        "pytest -m recovery",
        "smoke_test.py --wait",
        "npm run test:e2e",
    ):
        assert result.stdout.count(gate) == 1, gate
