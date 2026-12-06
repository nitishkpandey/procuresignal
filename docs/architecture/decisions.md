# Architecture decisions

| Decision | Implemented design |
| --- | --- |
| Authentication and tenancy | Argon2 password hashing, short-lived JWT access tokens, revocable refresh sessions in HTTP-only cookies, and authorization through organization membership and roles. SSO and SCIM need external identity mapping and an identity provider. |
| Notifications | One rules and outbox system handles deduplication, retries, and delivery state. In-app transport is implemented. Email and collaboration channels attach at the transport interface. |
| ERP integration | Vendor-specific adapters need a customer sandbox and an agreed write/read contract. ERP writeback remains outside the current product. |
| Search | PostgreSQL full-text search and pgvector share one data store. Lexical retrieval and its ranking floor run without external services. Hybrid retrieval uses embeddings when configured and surfaces degraded ranking when the provider fails. |
| Supplier identity | The registry stores canonical IDs, aliases, optional country and LEI, and article mentions with attribution and confidence. Watchlists and downstream analysis use canonical IDs. |
| AI and human decisions | One bounded tool-using loop proposes supplier mitigations and checks evidence against stored risk events. The approval endpoint owns the role check, decision state, and audit record. Scheduled retrieval, scoring, and notification handling use application code. |
| Infrastructure | Revisit event streaming when queue throughput or independent consumers require it, external search when PostgreSQL cannot meet ranking or latency needs, a warehouse when analytics has consumers, learning-to-rank when there is enough feedback to evaluate, and a graph when multi-tier supply chains become a requirement. |
