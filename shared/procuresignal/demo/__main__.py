"""Populate a registered demo account without exposing a production endpoint."""

import argparse
import asyncio
import json
import os
from dataclasses import asdict

from procuresignal.config.database import session_scope
from procuresignal.demo.seed import DemoSeedReceipt, demo_email, seed_demo_state


async def _seed(email: str) -> DemoSeedReceipt:
    async with session_scope() as session:
        receipt = await seed_demo_state(session, email=email)
        await session.commit()
        return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-demo-data", action="store_true", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    if os.getenv("DEMO_SEED_ALLOWED") != "1":
        parser.error("set DEMO_SEED_ALLOWED=1 for an isolated demo database")
    try:
        receipt = asyncio.run(_seed(demo_email(args.email)))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(asdict(receipt), sort_keys=True))


if __name__ == "__main__":
    main()
