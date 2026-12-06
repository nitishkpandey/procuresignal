# Production readiness

ProcureSignal ships tenant-scoped accounts, a supplier registry, personalized risk feeds, lexical and hybrid search, watchlists, in-app notifications, evidence-linked analyses, human approval, and subject data export and erasure.

## Release evidence

Run `scripts/verify.sh all` on a clean checkout and confirm the hosted GitHub Actions run for the same commit. The verifier checks the privacy documents, the search ranking floor, the application and migration tests, dependency advisories, production images, PostgreSQL recovery, Prometheus rules and Grafana provisioning, and the authenticated browser workflow. See [prerequisites and verification groups](../CONTRIBUTING.md).

The [demo runbook](demo.md) uses synthetic data and runs without vendor credentials. Keyword search and in-app notification delivery work in this setup. Live chat, new agent analyses, and embedding-backed retrieval require OpenAI configuration.

## Production launch checklist

- Select an EU-residency-capable host and configure TLS, production secrets, network boundaries, monitoring ownership, and outbound transfer controls.
- Agree the recovery point and recovery time objectives. Configure encrypted off-host backup storage, scheduled backups, periodic restore drills, and alert ownership. [Recovery runbook](operations/backup-and-restore.md)
- Complete the controller details, lawful-basis and data-transfer decisions, and audit retention review. [Processing record](processing-record.md)
- Confirm commercial terms for each enabled news or market data source. [Content licensing](operations/content-licensing.md)
- Select and validate an email delivery provider if external alerts are part of launch. The current delivery channel is in-app. Slack and Teams remain optional.
- Configure and validate live vendor credentials for the providers in the launch scope. Test AI quality and cost against realistic traffic before setting operational targets. [Initial SLOs](operations/service-level-objectives.md)
