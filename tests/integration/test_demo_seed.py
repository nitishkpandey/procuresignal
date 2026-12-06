"""Demo seeds require a deliberate opt-in and preserve existing buyer decisions."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from procuresignal.auth.service import register
from procuresignal.demo.seed import seed_demo_state
from procuresignal.models import (
    AgentRecommendation,
    AgentRun,
    AgentStep,
    AlertRule,
    NewsArticleProcessed,
    NewsArticleRaw,
    Notification,
    RiskEvent,
    Supplier,
    SupplierAlias,
    UserNewsFeed,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

EMAIL = "buyer@example.org"
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("guard", "arguments", "reason"),
    [
        ("0", ["--confirm-demo-data", "--email", EMAIL], "DEMO_SEED_ALLOWED"),
        ("1", ["--email", EMAIL], "--confirm-demo-data"),
        ("1", ["--confirm-demo-data", "--email", "buyer@example.com"], "reserved"),
    ],
)
def test_seed_cli_requires_explicit_demo_inputs(guard, arguments, reason) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "procuresignal.demo", *arguments],
        env={**os.environ, "DATABASE_URL": "invalid-url", "DEMO_SEED_ALLOWED": guard},
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert reason in result.stderr


async def test_seed_requires_a_registered_buyer(async_session: AsyncSession) -> None:
    with pytest.raises(ValueError, match="register"):
        await seed_demo_state(async_session, email=EMAIL)
    assert await async_session.scalar(select(func.count()).select_from(Supplier)) == 0


async def test_seed_is_idempotent_and_preserves_a_decision(async_session: AsyncSession) -> None:
    await register(async_session, email=EMAIL, password="synthetic-buyer-password")
    await async_session.commit()

    first = await seed_demo_state(async_session, email=EMAIL)
    await async_session.commit()

    recommendation = (await async_session.scalars(select(AgentRecommendation))).one()
    assert recommendation.status == "proposed"
    assert recommendation.evidence_event_keys == [first.event_key]
    assert (await async_session.scalars(select(Notification))).one().status == "delivered"
    recommendation.status = "approved"
    await async_session.commit()

    assert await seed_demo_state(async_session, email=EMAIL.upper()) == first
    for model in (
        Supplier,
        SupplierAlias,
        NewsArticleRaw,
        NewsArticleProcessed,
        RiskEvent,
        UserNewsFeed,
        AlertRule,
        Notification,
        AgentRun,
        AgentStep,
        AgentRecommendation,
    ):
        assert await async_session.scalar(select(func.count()).select_from(model)) == 1
    assert recommendation.status == "approved"
