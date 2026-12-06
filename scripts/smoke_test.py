"""Smoke-test authenticated REST and WebSocket routes on an isolated, keyless stack."""

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
import uuid

import httpx


class Checker:
    def __init__(self) -> None:
        self.failures = 0

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        mark = "✓" if ok else "✗"
        print(f"  {mark} {name}" + (f" - {detail}" if detail and not ok else ""))
        if not ok:
            self.failures += 1


def wait_for_health(base: str, timeout: float = 60.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base}/health", timeout=3.0)
            if r.status_code == 200:
                return True
        except httpx.RequestError:
            pass
        time.sleep(2.0)
    return False


async def check_keyless_websocket(ws_url: str, conversation_id: str, token: str) -> None:
    import websockets

    url = f"{ws_url}/api/ws/chat/{conversation_id}"
    async with websockets.connect(url, subprotocols=["bearer", token]) as ws:
        assert ws.subprotocol == "bearer", "WebSocket authentication was not negotiated"
        frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
        assert frame == {
            "type": "error",
            "content": "Chat is unavailable: OPENAI_API_KEY not configured",
        }, f"unexpected keyless chat response: {frame!r}"


def main() -> int:
    parser = argparse.ArgumentParser(description="ProcureSignal full-stack smoke test")
    parser.add_argument("--wait", action="store_true", help="poll /health before running")
    parser.add_argument("--api-url", default=os.getenv("API_URL", "http://localhost:8000"))
    parser.add_argument("--ws-url", default=os.getenv("WS_URL", "ws://localhost:8000"))
    args = parser.parse_args()

    api = args.api_url.rstrip("/")
    c = Checker()
    email = f"smoke+{uuid.uuid4().hex}@example.org"

    if args.wait:
        print(f"Waiting for {api}/health ...")
        if not wait_for_health(api):
            print("✗ API never became healthy", file=sys.stderr)
            return 1

    print("REST checks:")
    r = httpx.get(f"{api}/health", timeout=5.0)
    c.check("GET /health", r.status_code == 200 and r.json().get("status") == "healthy")

    r = httpx.get(f"{api}/api/health", timeout=5.0)
    c.check(
        "GET /api/health database connected",
        r.status_code == 200 and r.json().get("database") == "connected",
    )

    response = httpx.post(
        f"{api}/api/auth/register",
        json={"email": email, "password": secrets.token_urlsafe(24)},
        timeout=10.0,
    )
    if response.status_code != 201:
        print(f"Registration failed (HTTP {response.status_code})", file=sys.stderr)
        return 1
    token = response.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    c.check(
        "GET /api/feed refuses anonymous access", httpx.get(f"{api}/api/feed").status_code == 401
    )

    prefs = {
        "interested_categories": ["automotive"],
        "interested_suppliers": ["Bosch"],
        "interested_regions": ["Germany"],
        "interested_signals": ["tariff"],
        "excluded_categories": [],
        "excluded_suppliers": [],
        "excluded_regions": [],
        "excluded_signals": [],
    }
    r = httpx.post(f"{api}/api/preferences", json=prefs, headers=auth, timeout=10.0)
    c.check("POST /api/preferences", r.status_code == 200)
    r = httpx.get(f"{api}/api/preferences", headers=auth, timeout=10.0)
    c.check(
        "GET /api/preferences round-trips",
        r.status_code == 200
        and "bosch" in [s.lower() for s in r.json().get("interested_suppliers", [])],
    )

    r = httpx.get(f"{api}/api/feed", params={"limit": 10}, headers=auth, timeout=20.0)
    body = r.json() if r.status_code == 200 else {}
    c.check(
        "GET /api/feed valid shape",
        r.status_code == 200
        and isinstance(body.get("articles"), list)
        and body.get("total_count", -1) >= 0,
    )

    r = httpx.get(
        f"{api}/api/search", params={"q": "tariff", "limit": 5}, headers=auth, timeout=10.0
    )
    body = r.json() if r.status_code == 200 else {}
    c.check(
        "GET /api/search valid shape",
        r.status_code == 200
        and isinstance(body.get("results"), list)
        and body.get("query") == "tariff",
    )

    r = httpx.post(f"{api}/api/conversations", headers=auth, timeout=10.0)
    conv_id = r.json().get("conversation_id") if r.status_code == 200 else None
    c.check("POST /api/conversations", bool(conv_id))

    r = httpx.get(f"{api}/api/conversations", headers=auth, timeout=10.0)
    ids = (
        [conv.get("conversation_id") for conv in r.json().get("conversations", [])]
        if r.status_code == 200
        else []
    )
    c.check("GET /api/conversations lists new id", conv_id in ids)

    if conv_id:
        r = httpx.get(f"{api}/api/conversations/{conv_id}/messages", headers=auth, timeout=10.0)
        c.check("GET messages (empty)", r.status_code == 200 and r.json().get("total_count") == 0)

    print("WebSocket check:")
    if conv_id:
        try:
            asyncio.run(check_keyless_websocket(args.ws_url.rstrip("/"), conv_id, token))
            c.check("Authenticated WebSocket returns the keyless chat status", True)
        except Exception as exc:
            c.check("Authenticated WebSocket returns the keyless chat status", False, str(exc))

    print()
    if c.failures:
        print(f"SMOKE TEST FAILED: {c.failures} check(s) failed.")
        return 1
    print("SMOKE TEST PASSED: all checks green.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
