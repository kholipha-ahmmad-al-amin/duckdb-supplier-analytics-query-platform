import duckdb
import hashlib
import json
import uuid
from datetime import date, datetime, timezone


class DomainError(Exception):
    def __init__(self, kind, message):
        self.kind = kind
        self.message = message


class SupplierAnalyticsPlatform:
    def __init__(self, database_path="/tmp/duckdb_supplier_analytics_283.duckdb"):
        self.connection = duckdb.connect(database_path)
        self._migrate()

    def _migrate(self):
        self.connection.execute("""
            create table if not exists suppliers (
              supplier_id varchar primary key,
              display_name varchar not null,
              risk_tier varchar not null,
              active boolean not null default true,
              created_at timestamp not null
            );
            create table if not exists metric_snapshots (
              snapshot_id varchar primary key,
              supplier_id varchar not null,
              period_start date not null,
              received_quantity double not null,
              rejected_quantity double not null,
              scheduled_shipments integer not null,
              on_time_shipments integer not null,
              source_hash varchar not null,
              ingested_by varchar not null,
              ingested_at timestamp not null,
              unique(supplier_id, period_start)
            );
            create table if not exists query_runs (
              run_id varchar primary key,
              template_id varchar not null,
              supplier_id varchar,
              requested_by varchar not null,
              state varchar not null,
              result_json varchar not null,
              result_hash varchar not null,
              created_at timestamp not null
            );
            create table if not exists publication_decisions (
              decision_id varchar primary key,
              run_id varchar unique not null,
              state varchar not null,
              reason varchar not null,
              expires_on date,
              decided_by varchar not null,
              decided_at timestamp not null
            );
            create table if not exists audit_events (
              event_id varchar primary key,
              entity_type varchar not null,
              entity_id varchar not null,
              action varchar not null,
              actor_id varchar not null,
              actor_role varchar not null,
              details varchar not null,
              occurred_at timestamp not null
            );
        """)

    def _now(self):
        return datetime.now(timezone.utc)

    def _need(self, role, expected):
        if role != expected:
            raise DomainError("forbidden", "role is not authorized for this action")

    def _actor(self, actor_id):
        if not actor_id or not actor_id.strip():
            raise DomainError("validation", "actor identity is required")

    def _hash(self, value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    def _log(self, entity_type, entity_id, action, actor_id, actor_role, details):
        self.connection.execute(
            "insert into audit_events values (?, ?, ?, ?, ?, ?, ?, ?)",
            [str(uuid.uuid4()), entity_type, entity_id, action, actor_id, actor_role, details, self._now()],
        )

    def _supplier(self, supplier_id):
        row = self.connection.execute(
            "select supplier_id, active from suppliers where supplier_id = ?", [supplier_id]
        ).fetchone()
        if not row:
            raise DomainError("not_found", "supplier does not exist")
        return row

    def _run(self, run_id):
        row = self.connection.execute(
            "select run_id, requested_by, state from query_runs where run_id = ?", [run_id]
        ).fetchone()
        if not row:
            raise DomainError("not_found", "query run does not exist")
        return row

    def register_supplier(self, role, actor_id, supplier_id, display_name, risk_tier):
        self._need(role, "analytics-admin")
        self._actor(actor_id)
        if not supplier_id.startswith("SUP-") or len(display_name.strip()) < 3 or risk_tier not in {"standard", "elevated", "critical"}:
            raise DomainError("validation", "supplier ID, display name, and approved risk tier are required")
        try:
            self.connection.execute(
                "insert into suppliers values (?, ?, ?, true, ?)",
                [supplier_id, display_name.strip(), risk_tier, self._now()],
            )
        except duckdb.ConstraintException:
            raise DomainError("conflict", "supplier already exists")
        self._log("supplier", supplier_id, "supplier_registered", actor_id, role, f"risk_tier={risk_tier}")
        return {"supplierId": supplier_id, "riskTier": risk_tier, "active": True}

    def ingest_metric(self, role, actor_id, snapshot_id, supplier_id, period_start, received, rejected, scheduled, on_time):
        self._need(role, "analytics-analyst")
        self._actor(actor_id)
        self._supplier(supplier_id)
        try:
            period = date.fromisoformat(period_start)
        except ValueError:
            raise DomainError("validation", "periodStart must be an ISO date")
        if not snapshot_id.startswith("MET-") or min(received, rejected, scheduled, on_time) < 0 or received <= 0 or rejected > received or scheduled <= 0 or on_time > scheduled:
            raise DomainError("validation", "validated quantity and shipment metrics are required")
        payload = {"supplierId": supplier_id, "periodStart": period_start, "received": received, "rejected": rejected, "scheduled": scheduled, "onTime": on_time}
        try:
            self.connection.execute(
                "insert into metric_snapshots values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [snapshot_id, supplier_id, period, received, rejected, scheduled, on_time, self._hash(payload), actor_id, self._now()],
            )
        except duckdb.ConstraintException:
            raise DomainError("conflict", "supplier metric snapshot already exists for the period")
        self._log("metric_snapshot", snapshot_id, "metric_ingested", actor_id, role, f"source_hash={self._hash(payload)}")
        return {"snapshotId": snapshot_id, "supplierId": supplier_id, "periodStart": period_start, "sourceHash": self._hash(payload)}

    def run_supplier_quality_window(self, role, actor_id, run_id, supplier_id=""):
        self._need(role, "analytics-analyst")
        self._actor(actor_id)
        if not run_id.startswith("RUN-"):
            raise DomainError("validation", "run ID is required")
        if self.connection.execute("select 1 from query_runs where run_id = ?", [run_id]).fetchone():
            raise DomainError("conflict", "query run already exists")
        if supplier_id:
            self._supplier(supplier_id)
        rows = self.connection.execute("""
            with windowed as (
              select supplier_id, period_start, received_quantity, rejected_quantity, scheduled_shipments, on_time_shipments
              from metric_snapshots where (? = '' or supplier_id = ?)
            )
            select supplier_id,
                   count(*) as reporting_periods,
                   round(sum(on_time_shipments) * 100.0 / sum(scheduled_shipments), 2) as on_time_rate,
                   round(sum(rejected_quantity) * 100.0 / sum(received_quantity), 2) as rejection_rate,
                   sum(rejected_quantity) as rejected_quantity,
                   max(period_start)::varchar as latest_period,
                   case when sum(rejected_quantity) * 100.0 / sum(received_quantity) >= 5 then 'critical'
                        when sum(on_time_shipments) * 100.0 / sum(scheduled_shipments) < 90 then 'elevated'
                        else 'standard' end as query_risk_band
            from windowed group by supplier_id order by supplier_id
        """, [supplier_id, supplier_id]).fetchall()
        if not rows:
            raise DomainError("not_found", "no metric snapshots match the query filter")
        columns = [item[0] for item in self.connection.description]
        result = [dict(zip(columns, row)) for row in rows]
        result_json = json.dumps(result, sort_keys=True)
        self.connection.execute(
            "insert into query_runs values (?, ?, ?, ?, ?, ?, ?, ?)",
            [run_id, "supplier_quality_window", supplier_id or None, actor_id, "calculated", result_json, self._hash(result), self._now()],
        )
        self._log("query_run", run_id, "query_calculated", actor_id, role, f"rows={len(result)} result_hash={self._hash(result)}")
        return {"runId": run_id, "state": "calculated", "result": result, "resultHash": self._hash(result)}

    def review_query(self, role, actor_id, run_id, notes):
        self._need(role, "analytics-reviewer")
        self._actor(actor_id)
        run = self._run(run_id)
        if run[2] != "calculated":
            raise DomainError("conflict", "only calculated query runs can be reviewed")
        if actor_id == run[1] or len(notes.strip()) < 20:
            raise DomainError("validation", "independent reviewer and substantial review evidence are required")
        self.connection.execute("update query_runs set state = 'reviewed' where run_id = ?", [run_id])
        self._log("query_run", run_id, "query_reviewed", actor_id, role, notes.strip())
        return {"runId": run_id, "state": "reviewed"}

    def decide_publication(self, role, actor_id, run_id, publish, reason, expires_on=""):
        self._need(role, "analytics-director")
        self._actor(actor_id)
        run = self._run(run_id)
        if run[2] != "reviewed":
            raise DomainError("conflict", "only reviewed query runs can be decided")
        if len(reason.strip()) < 15:
            raise DomainError("validation", "a substantial decision reason is required")
        expiry = None
        if publish:
            try:
                expiry = date.fromisoformat(expires_on)
            except ValueError:
                raise DomainError("validation", "published insight requires an ISO expiry date")
            if expiry <= date.today():
                raise DomainError("validation", "publication expiry must be in the future")
        state = "published" if publish else "rejected"
        self.connection.execute("update query_runs set state = ? where run_id = ?", [state, run_id])
        self.connection.execute(
            "insert into publication_decisions values (?, ?, ?, ?, ?, ?, ?)",
            [str(uuid.uuid4()), run_id, state, reason.strip(), expiry, actor_id, self._now()],
        )
        self._log("query_run", run_id, f"query_{state}", actor_id, role, reason.strip())
        return {"runId": run_id, "state": state, "expiresOn": str(expiry) if expiry else ""}

    def revoke_publication(self, role, actor_id, run_id, reason):
        self._need(role, "analytics-director")
        self._actor(actor_id)
        run = self._run(run_id)
        if run[2] != "published":
            raise DomainError("conflict", "only published query runs can be revoked")
        if len(reason.strip()) < 15:
            raise DomainError("validation", "a substantial revocation reason is required")
        self.connection.execute("update query_runs set state = 'revoked' where run_id = ?", [run_id])
        self.connection.execute("update publication_decisions set state = 'revoked' where run_id = ?", [run_id])
        self._log("query_run", run_id, "publication_revoked", actor_id, role, reason.strip())
        return {"runId": run_id, "state": "revoked"}

    def events(self, entity_type, entity_id):
        rows = self.connection.execute(
            "select action, actor_id, actor_role, details, occurred_at::varchar from audit_events where entity_type = ? and entity_id = ? order by occurred_at",
            [entity_type, entity_id],
        ).fetchall()
        return [dict(zip(["action", "actorId", "actorRole", "details", "occurredAt"], row)) for row in rows]
