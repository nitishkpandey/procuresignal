# Keyless local demo

Copy `.env.example` to `.env`, set a generated `AUTH_SECRET_KEY`, and set `AUTH_COOKIE_INSECURE=true` for HTTP on localhost. Leave provider credentials empty. Start the demo project with an isolated database and without the scheduled ingestion services.

```bash
docker compose -p procuresignal-demo up -d --wait postgres redis migrate api worker frontend
```

Visit [ProcureSignal](http://localhost:3002) and register an owner account, for example `buyer@example.org`. Use a unique password of at least 12 characters. Then run:

```bash
docker compose -p procuresignal-demo exec -T -e DEMO_SEED_ALLOWED=1 api \
  python -m procuresignal.demo --confirm-demo-data --email buyer@example.org
```

The seeder requires both opt-ins and an existing account at the reserved `example.org` domain. It returns stable identifiers and preserves existing decisions if run again. Use it with a disposable demo database since the synthetic article and supplier are visible to other users of that database.

1. Reload and verify the session resumes. Open **Demo supplier factory disruption** in the feed.
2. Open **Search**, then search for `factory disruption`. The no-key instance uses keyword ranking.
3. In **Watchlists**, create a list, find **Demo Components**, and click **Watch**. Open the notification bell to see the in-app alert.
4. Open **Analyses** and inspect the evidence attached to **Qualify a second source**. Approve with a note, then reload to confirm the decision persists.

The seeded evidence and recommendation are synthetic. Starting a new analysis or opening chat requires OpenAI configuration. The automated proof runs from an isolated fresh stack with `scripts/verify.sh system`. It captures failure screenshots and retains Compose diagnostics in the command output.

When you are finished, stop the demo with `docker compose -p procuresignal-demo down`. Add `--volumes` only when intentionally resetting the disposable demo database.
