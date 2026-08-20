import os
import tempfile
from src.platform import DomainError, SupplierAnalyticsPlatform


def fails(kind, action):
    try:
        action()
        return False
    except DomainError as error:
        return error.kind == kind


with tempfile.TemporaryDirectory() as folder:
    platform = SupplierAnalyticsPlatform(os.path.join(folder, "analytics.duckdb"))
    platform.register_supplier("analytics-admin", "admin-283", "SUP-283", "Northstar Components", "elevated")
    platform.ingest_metric("analytics-analyst", "analyst-283", "MET-283-01", "SUP-283", "2026-01-01", 1000, 40, 20, 18)
    platform.ingest_metric("analytics-analyst", "analyst-283", "MET-283-02", "SUP-283", "2026-02-01", 1200, 72, 24, 20)
    result = platform.run_supplier_quality_window("analytics-analyst", "analyst-283", "RUN-283", "SUP-283")
    assert result["result"][0]["query_risk_band"] == "critical"
    assert result["result"][0]["rejection_rate"] == 5.09
    platform.review_query("analytics-reviewer", "reviewer-283", "RUN-283", "Independent review confirms source periods, query result, and risk classification.")
    assert platform.decide_publication("analytics-director", "director-283", "RUN-283", True, "Publication is approved with a supplier remediation monitoring window.", "2027-08-20")["state"] == "published"
    assert platform.revoke_publication("analytics-director", "director-283", "RUN-283", "Corrected source metrics require controlled publication revocation.")["state"] == "revoked"
    assert len(platform.events("query_run", "RUN-283")) == 4
    assert fails("validation", lambda: platform.ingest_metric("analytics-analyst", "a", "", "SUP-283", "bad", 1, 0, 1, 1))
    assert fails("conflict", lambda: platform.register_supplier("analytics-admin", "a", "SUP-283", "Duplicate Supplier", "standard"))
    assert fails("forbidden", lambda: platform.decide_publication("analytics-analyst", "a", "RUN-283", True, "Publication is approved with a supplier remediation monitoring window.", "2027-08-20"))
    assert fails("not_found", lambda: platform.review_query("analytics-reviewer", "a", "RUN-MISSING", "Independent review confirms source periods, query result, and risk classification."))
    early = platform.run_supplier_quality_window("analytics-analyst", "new-analyst", "RUN-EARLY", "SUP-283")
    assert early["state"] == "calculated"
    assert fails("conflict", lambda: platform.decide_publication("analytics-director", "a", "RUN-EARLY", True, "Publication is approved with a supplier remediation monitoring window.", "2027-08-20"))
print("DuckDBSupplierAnalyticsTest passed")
