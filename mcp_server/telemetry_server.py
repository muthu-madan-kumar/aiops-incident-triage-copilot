import json
from pathlib import Path
from typing import Optional
from mcp.server.mcpserver import MCPServer

# Initialize standard Model Context Protocol (MCP v2) server
mcp = MCPServer("Enterprise-AIOps-Telemetry-Server")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> list[dict]:
    path = DATA_DIR / filename
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


@mcp.tool()
def get_incident_details(incident_id: str) -> str:
    """Retrieve ITIL incident ticket metadata, symptoms, severity, and affected services."""
    incidents = _load_json("incidents.json")
    for inc in incidents:
        if inc["incident_id"].lower() == incident_id.strip().lower():
            return json.dumps(inc, indent=2)
    return json.dumps({"error": f"Incident {incident_id} not found."})


@mcp.tool()
def fetch_service_logs(
    service_name: str,
    severity: Optional[str] = None,
    limit: int = 20,
) -> str:
    """Fetch recent structured telemetry logs for a given microservice, optionally filtered by log level (INFO, WARN, ERROR)."""
    log_path = DATA_DIR / "service_logs.jsonl"
    if not log_path.exists():
        return json.dumps([])

    matches = []
    with log_path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("service", "").lower() != service_name.strip().lower():
                continue
            if severity and entry.get("level", "").upper() != severity.strip().upper():
                continue
            matches.append(entry)

    return json.dumps(matches[-limit:], indent=2)


@mcp.tool()
def get_service_metrics(service_name: str) -> str:
    """Retrieve current runtime health metrics (CPU, latency P99, error rate, DB pool usage) for a service."""
    metrics_snapshot = {
        "checkout-api": {
            "cpu_percent": 38.4,
            "memory_percent": 64.1,
            "p99_latency_ms": 29850,
            "http_5xx_rate_percent": 42.3,
            "db_active_connections": 35,
            "db_max_connections_with_overflow": 35,
            "status": "CRITICAL_SATURATION",
        },
        "aem-dispatcher": {
            "cpu_percent": 22.0,
            "cache_hit_ratio_percent": 91.5,
            "upstream_504_count_5m": 412,
            "status": "DEGRADED_UPSTREAM",
        },
        "payment-gateway-adapter": {
            "cpu_percent": 14.2,
            "p99_latency_ms": 148,
            "http_5xx_rate_percent": 0.01,
            "status": "HEALTHY",
        },
        "aem-publish-cluster": {
            "cpu_percent": 94.2,
            "active_threads": 200,
            "max_threads": 200,
            "status": "CRITICAL_CPU",
        },
    }
    data = metrics_snapshot.get(
        service_name.strip().lower(),
        {"error": f"No telemetry metrics registered for service '{service_name}'"},
    )
    return json.dumps({"service": service_name, "metrics": data}, indent=2)


@mcp.tool()
def check_recent_deployments(service_name: str) -> str:
    """Check recent CI/CD releases or ITIL change records (CHG) for a service to detect change-induced regressions."""
    deployments = _load_json("deployments.json")
    matches = [
        d for d in deployments
        if d.get("service_name", "").lower() == service_name.strip().lower()
    ]
    return json.dumps(matches, indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
