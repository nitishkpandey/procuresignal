"""Seed an existing demo account with a traceable procurement scenario."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from procuresignal.auth.service import normalize_email
from procuresignal.models import (
    AgentRecommendation,
    AgentRun,
    AgentStep,
    AlertRule,
    Membership,
    NewsArticleProcessed,
    NewsArticleRaw,
    Notification,
    RiskEvent,
    Supplier,
    SupplierAlias,
    User,
    UserNewsFeed,
)
from procuresignal.models.auth import Organization
from procuresignal.suppliers.normalization import normalize

SUPPLIER_ID = "demo-components"
SUPPLIER_NAME = "Demo Components Europe GmbH"
ARTICLE_TITLE = "Demo supplier factory disruption"
ARTICLE_URL = "https://example.test/procuresignal/factory-disruption"
EVENT_KEY = "demo-factory-disruption"
EVIDENCE = "A synthetic factory outage interrupted component production."
CATEGORY = "manufacturing"


@dataclass(frozen=True)
class DemoSeedReceipt:
    supplier_id: str
    event_key: str
    notification_id: str
    analysis_id: str


def demo_email(email: str) -> str:
    address = normalize_email(email)
    local, separator, domain = address.partition("@")
    if not local or not separator or domain != "example.org":
        raise ValueError("use a reserved @example.org demo account")
    return address


async def seed_demo_state(session: AsyncSession, *, email: str) -> DemoSeedReceipt:
    """Stage an idempotent demo scenario in the caller's transaction."""
    address = demo_email(email)
    result = await session.execute(
        select(User, Membership, Organization)
        .join(Membership, Membership.user_id == User.id)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(User.email == address, User.is_active.is_(True))
    )
    account = result.one_or_none()
    if account is None:
        raise ValueError("register the demo account before seeding")
    user, membership, organization = account
    if session.get_bind().dialect.name == "postgresql":
        # Serialize first-time inserts for shared fixtures and concurrent seeds for a user.
        await session.execute(text("SELECT pg_advisory_xact_lock(2124071951)"))

    now = datetime.utcnow()
    supplier = await session.scalar(select(Supplier).where(Supplier.public_id == SUPPLIER_ID))
    if supplier is None:
        supplier = Supplier(
            public_id=SUPPLIER_ID,
            canonical_name=SUPPLIER_NAME,
            normalized_name=normalize(SUPPLIER_NAME),
            country="DE",
        )
        session.add(supplier)
        await session.flush()
        session.add(
            SupplierAlias(
                supplier_id=supplier.id,
                alias="Demo Components",
                normalized_alias=normalize("Demo Components"),
            )
        )

    article = await session.scalar(
        select(NewsArticleProcessed)
        .join(NewsArticleRaw, NewsArticleRaw.id == NewsArticleProcessed.raw_article_id)
        .where(NewsArticleRaw.ingest_hash == EVENT_KEY)
    )
    if article is None:
        raw = NewsArticleRaw(
            provider="demo",
            query_group="demo",
            ingest_hash=EVENT_KEY,
            title=ARTICLE_TITLE,
            description=EVIDENCE,
            article_url=ARTICLE_URL,
            canonical_url=ARTICLE_URL,
            source_name="ProcureSignal demo",
            published_at=now,
            ingested_at=now,
            enrichment_status="completed",
        )
        session.add(raw)
        await session.flush()
        article = NewsArticleProcessed(
            raw_article_id=raw.id,
            normalized_title=ARTICLE_TITLE,
            summary=EVIDENCE,
            top_level_category=CATEGORY,
            detected_suppliers=[SUPPLIER_NAME],
            signal_tags=["supply_disruption"],
            processing_status="completed",
            processed_at=now,
        )
        session.add(article)
        await session.flush()

    event = await session.scalar(select(RiskEvent).where(RiskEvent.event_key == EVENT_KEY))
    if event is None:
        event = RiskEvent(
            event_key=EVENT_KEY,
            processed_article_id=article.id,
            risk_type="supply_disruption",
            severity="high",
            confidence=1.0,
            affected_suppliers=[SUPPLIER_NAME],
            affected_supplier_ids=[SUPPLIER_ID],
            evidence_snippet=EVIDENCE,
            recommendation="Qualify a second source.",
            source_name="ProcureSignal demo",
            source_url=ARTICLE_URL,
            published_at=now,
        )
        session.add(event)
        await session.flush()

    feed = await session.scalar(
        select(UserNewsFeed).where(
            UserNewsFeed.user_id == user.public_id,
            UserNewsFeed.processed_article_id == article.id,
        )
    )
    if feed is None:
        session.add(
            UserNewsFeed(
                user_id=user.public_id,
                processed_article_id=article.id,
                top_level_category=CATEGORY,
                rank_score=1.0,
                match_reasons={"demo": True},
                surfaced_at=now,
            )
        )

    rule_id = f"demo-alert-{organization.public_id}"
    rule = await session.scalar(select(AlertRule).where(AlertRule.public_id == rule_id))
    if rule is None:
        rule = AlertRule(
            public_id=rule_id,
            organization_id=membership.organization_id,
            name="Demo supplier disruption",
            normalized_name="demo supplier disruption",
            created_by_user_id=user.id,
        )
        session.add(rule)
        await session.flush()

    notification_id = f"demo-notice-{user.public_id}"
    if not await session.scalar(
        select(Notification.id).where(Notification.public_id == notification_id)
    ):
        session.add(
            Notification(
                public_id=notification_id,
                organization_id=membership.organization_id,
                alert_rule_id=rule.id,
                risk_event_id=event.id,
                recipient_user_id=user.id,
                subject=ARTICLE_TITLE,
                body=EVIDENCE,
                supplier_public_ids=[SUPPLIER_ID],
                status="delivered",
                delivered_at=now,
            )
        )

    analysis_id = f"demo-analysis-{user.public_id}"
    if not await session.scalar(select(AgentRun.id).where(AgentRun.public_id == analysis_id)):
        run = AgentRun(
            public_id=analysis_id,
            organization_id=membership.organization_id,
            requested_by_user_id=user.id,
            supplier_public_id=SUPPLIER_ID,
            model="demo-fixture",
            status="completed",
            step_count=1,
            started_at=now,
            finished_at=now,
        )
        session.add(run)
        await session.flush()
        session.add_all(
            [
                AgentStep(
                    run_id=run.id,
                    ordinal=1,
                    kind="evidence_check",
                    payload_json={"verified": [EVENT_KEY], "dropped": []},
                ),
                AgentRecommendation(
                    run_id=run.id,
                    ordinal=1,
                    title="Qualify a second source",
                    rationale=EVIDENCE,
                    evidence_event_keys=[EVENT_KEY],
                ),
            ]
        )

    await session.flush()
    return DemoSeedReceipt(SUPPLIER_ID, EVENT_KEY, notification_id, analysis_id)
