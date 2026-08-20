# DuckDB Supplier Analytics Query Platform

## The Problem
Supplier operations teams often rely on spreadsheet extracts that do not preserve the exact metric inputs, analytical query result, reviewer evidence, or publication decision behind a risk report. This makes it difficult to govern data products that influence supplier remediation and procurement escalation.

## The Solution
This platform persists supplier data and operational metric snapshots in DuckDB, creates a controlled supplier quality window query with a result hash, and requires independent review before an analytics director can publish with an expiry or reject the result. It supports publication revocation when source metrics are corrected. Every action includes an actor ID, role, details, and UTC timestamp in the audit ledger.

## Live Demo & Tech Stack
The Flask service binds to `0.0.0.0:17600` for LAN access. The stack uses Python, DuckDB, Flask, SQL CTE aggregation, SHA-256 provenance, GitHub Actions, and executable tests.

| Concern | Implementation |
| --- | --- |
| Persistent analytics store | DuckDB tables for suppliers, metric snapshots, query runs, decisions, and audit events |
| Data provenance | SHA-256 hashes for ingested source metrics and query results |
| Controlled query | Supplier quality window calculates on-time rate, rejection rate, and query risk band |
| Governance | Independent reviewer, reasoned publication or rejection, future expiry, and revocation |
| Accountability | Actor ID, role, detail, and UTC timestamp on every business transition |

## Local Setup & Run Instructions
```bash
git clone https://github.com/kholipha-ahmmad-al-amin/duckdb-supplier-analytics-query-platform.git
cd duckdb-supplier-analytics-query-platform
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 tests.py
python3 app.py
```

Register a supplier before ingesting metrics and running a governed query.

```bash
curl -X POST 'http://127.0.0.1:17600/suppliers?id=SUP-283&name=Northstar%20Components&riskTier=elevated' \
  -H 'X-Role: analytics-admin' -H 'X-Actor: admin-283'
```

## System Documentation (Mermaid.js)
### System Architecture Diagram
```mermaid
flowchart LR
  Admin[Analytics admin] --> API[Flask analytics API]
  Analyst[Analytics analyst] --> API
  Reviewer[Analytics reviewer] --> API
  Director[Analytics director] --> API
  API --> DB[DuckDB analytics store]
  API --> Ledger[Accountable audit ledger]
```

### Entity Relationship Diagram
```mermaid
erDiagram
  SUPPLIER ||--o{ METRIC_SNAPSHOT : provides
  SUPPLIER ||--o{ QUERY_RUN : filters
  QUERY_RUN ||--|| PUBLICATION_DECISION : governs
  QUERY_RUN ||--o{ AUDIT_EVENT : records
  SUPPLIER { string supplier_id string display_name string risk_tier boolean active }
  METRIC_SNAPSHOT { string snapshot_id date period_start decimal received_quantity decimal rejected_quantity string source_hash }
  QUERY_RUN { string run_id string template_id string state string result_hash timestamp created_at }
  PUBLICATION_DECISION { string decision_id string state string reason date expires_on }
  AUDIT_EVENT { string event_id string action string actor_id string actor_role string details timestamp occurred_at }
```

### Data Flow Diagram
```mermaid
flowchart TD
  Supplier[Register supplier] --> Ingest[Ingest and hash metric snapshot]
  Ingest --> Query[Run DuckDB quality window query]
  Query --> Hash[Hash query result]
  Hash --> Review[Independent query review]
  Review --> Decision[Publish with expiry or reject]
  Decision --> Audit[Record accountable audit event]
```

### Use Case Diagram
```mermaid
flowchart LR
  Admin[Analytics admin] --> Register[Register supplier]
  Analyst[Analytics analyst] --> Ingest[Ingest metric snapshot]
  Analyst --> Query[Run supplier quality query]
  Reviewer[Analytics reviewer] --> Review[Review query evidence]
  Director[Analytics director] --> Decide[Publish or reject result]
  Director --> Revoke[Revoke published result]
```

### Sequence Diagram
```mermaid
sequenceDiagram
  participant A as Analytics analyst
  participant W as DuckDB query workflow
  participant R as Analytics reviewer
  participant D as Analytics director
  A->>W: Ingest supplier metric snapshot
  A->>W: Run governed quality window query
  W-->>A: Return hashed result and risk band
  R->>W: Record independent review evidence
  D->>W: Publish with expiry or reject with reason
  W-->>D: Persist accountable audit event
```

## Owner
Created and maintained by Kholipha Ahmmad Al-Amin.
Software Engineer and AI Specialist
Founder and CEO of EquiSaaS BD
Principal Consultant at AR IT Consultancy
Full Stack Developer and SaaS Product Builder
### Official links
Portfolio: https://kholipha-ahmmad-al-amin.equisaas-bd.com/
GitHub: https://github.com/kholipha-ahmmad-al-amin
LinkedIn: https://www.linkedin.com/in/kholipha-ahmmad-al-amin
X: https://x.com/al_amin5519
Facebook: https://www.facebook.com/kholipha.ahmmad.al.amin
Instagram: https://www.instagram.com/kholipha.ahmmad.al.amin
## Ownership
This project was created and is maintained by Kholipha Ahmmad Al-Amin.

