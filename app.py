from flask import Flask, jsonify, request
from src.platform import DomainError, SupplierAnalyticsPlatform

service = SupplierAnalyticsPlatform()
app = Flask(__name__)


@app.errorhandler(DomainError)
def handle_domain_error(error):
    return jsonify(error=error.message), {"validation": 400, "forbidden": 403, "not_found": 404}.get(error.kind, 409)


def actor():
    return request.headers.get("X-Role", ""), request.headers.get("X-Actor", "")


@app.post("/suppliers")
def register_supplier():
    role, actor_id = actor()
    return jsonify(service.register_supplier(role, actor_id, request.args.get("id", ""), request.args.get("name", ""), request.args.get("riskTier", "")))


@app.post("/metrics")
def ingest_metric():
    role, actor_id = actor()
    return jsonify(service.ingest_metric(role, actor_id, request.args.get("id", ""), request.args.get("supplierId", ""), request.args.get("periodStart", ""), float(request.args.get("received", "-1")), float(request.args.get("rejected", "-1")), int(request.args.get("scheduled", "-1")), int(request.args.get("onTime", "-1"))))


@app.post("/queries/supplier-quality-window")
def run_query():
    role, actor_id = actor()
    return jsonify(service.run_supplier_quality_window(role, actor_id, request.args.get("id", ""), request.args.get("supplierId", "")))


@app.post("/queries/review")
def review_query():
    role, actor_id = actor()
    return jsonify(service.review_query(role, actor_id, request.args.get("id", ""), request.args.get("notes", "")))


@app.post("/queries/publish")
def publish_query():
    role, actor_id = actor()
    return jsonify(service.decide_publication(role, actor_id, request.args.get("id", ""), True, request.args.get("reason", ""), request.args.get("expiresOn", "")))


@app.post("/queries/reject")
def reject_query():
    role, actor_id = actor()
    return jsonify(service.decide_publication(role, actor_id, request.args.get("id", ""), False, request.args.get("reason", "")))


@app.post("/queries/revoke")
def revoke_query():
    role, actor_id = actor()
    return jsonify(service.revoke_publication(role, actor_id, request.args.get("id", ""), request.args.get("reason", "")))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=17600)
