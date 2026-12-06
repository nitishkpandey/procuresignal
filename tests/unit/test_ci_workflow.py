from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _ci_workflow() -> dict:
    return yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())


def test_ci_uses_the_committed_lock_for_lint_and_tests() -> None:
    workflow = _ci_workflow()

    assert workflow["env"]["POETRY_VERSION"] == "2.2.1"
    for job_name in ("lint", "test"):
        commands = "\n".join(step.get("run", "") for step in workflow["jobs"][job_name]["steps"])
        assert 'pip install "poetry==$POETRY_VERSION"' in commands
        assert "poetry install --no-interaction" in commands


def test_postgres_healthcheck_uses_the_configured_database_user() -> None:
    options = _ci_workflow()["jobs"]["test"]["services"]["postgres"]["options"]
    assert "pg_isready -U procuresignal" in options


def test_ci_postgres_can_provide_pgvector() -> None:
    """The stock image has no vector extension, so every migration run would fail at
    q2r3s4_pgvector — after the rest of the chain had already applied."""

    image = _ci_workflow()["jobs"]["test"]["services"]["postgres"]["image"]
    assert image.startswith("pgvector/pgvector:"), image


def test_dev_and_ci_agree_on_the_postgres_image() -> None:
    """A dev database that cannot run the migrations is a workstation that cannot run
    the app, discovered at the first `alembic upgrade` rather than at review."""

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    ci_image = _ci_workflow()["jobs"]["test"]["services"]["postgres"]["image"]

    assert compose["services"]["postgres"]["image"] == ci_image


def test_frontend_ci_installs_from_the_committed_lock() -> None:
    """npm install would resolve fresh versions and verify something nobody is shipping."""
    commands = "\n".join(
        step.get("run", "") for step in _ci_workflow()["jobs"]["frontend"]["steps"]
    )

    assert "npm ci" in commands
    assert "npm install" not in commands


def test_docker_images_are_not_built_from_an_unverified_frontend() -> None:
    assert "frontend" in _ci_workflow()["jobs"]["build"]["needs"]


def test_the_audit_job_blocks_rather_than_warns() -> None:
    """A non-blocking security job is one everybody learns to skim past."""
    audit = _ci_workflow()["jobs"]["audit"]

    for step in audit["steps"]:
        assert step.get("continue-on-error") is not True


def test_dependabot_covers_every_ecosystem_we_ship() -> None:
    config = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text())
    ecosystems = {entry["package-ecosystem"] for entry in config["updates"]}

    assert {"pip", "npm", "github-actions", "docker"} <= ecosystems


def test_ci_actions_run_on_supported_node_runtimes() -> None:
    """Old action majors embed EOL Node versions even when the app uses a newer Node."""
    minimum_node24_major = {
        "actions/checkout": 5,
        "actions/setup-python": 6,
        "actions/setup-node": 5,
    }
    observed: set[str] = set()

    for job in _ci_workflow()["jobs"].values():
        for step in job["steps"]:
            action, separator, version = step.get("uses", "").partition("@v")
            if action not in minimum_node24_major:
                continue
            assert separator, f"{action} must use a versioned major tag"
            observed.add(action)
            assert (
                int(version) >= minimum_node24_major[action]
            ), f"{action}@v{version} embeds an unsupported Node runtime"

    assert observed == minimum_node24_major.keys()


def test_frontend_uses_supported_node_and_ships_as_a_verified_image() -> None:
    workflow = _ci_workflow()
    frontend_setup = [
        step
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if step.get("uses", "").startswith("actions/setup-node@")
    ]
    assert frontend_setup
    assert all(step["with"]["node-version"] == "24" for step in frontend_setup)

    dockerfile = (ROOT / "frontend" / "Dockerfile").read_text()
    from_lines = [line for line in dockerfile.splitlines() if line.startswith("FROM node:")]
    assert from_lines
    assert all(line.startswith("FROM node:24-alpine") for line in from_lines)


def test_ci_uses_the_shared_verifier_for_each_job() -> None:
    jobs = _ci_workflow()["jobs"]
    for job, group in {
        "lint": "lint",
        "test": "backend",
        "frontend": "frontend",
        "audit": "audit",
        "build": "containers",
        "system": "system",
    }.items():
        assert any(step.get("run") == f"scripts/verify.sh {group}" for step in jobs[job]["steps"])
    for setting in ("TEST_DATABASE_URL", "REDIS_URL"):
        assert setting in jobs["test"]["env"]
    assert "build" in jobs["system"]["needs"]


def test_api_image_contains_recovery_tools_and_migrations() -> None:
    dockerfile = (ROOT / "Dockerfile.api").read_text()
    for entry in (
        "postgresql-client",
        "COPY ./migrations",
        "COPY ./alembic.ini",
        "COPY ./scripts/database_recovery.py",
    ):
        assert entry in dockerfile
