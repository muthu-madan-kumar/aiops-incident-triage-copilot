import json
from mcp_server.telemetry_server import (
    get_incident_details,
    fetch_service_logs,
    get_service_metrics,
    check_recent_deployments,
)
from agent.schemas import RCAReport, JudgeEvaluation


def test_mcp_incident_lookup():
    res = json.loads(get_incident_details("INC-2026-0412"))
    assert res["severity"] == "P1"
    assert "checkout-api" in res["affected_services"]


def test_mcp_log_filtering():
    logs = json.loads(fetch_service_logs("checkout-api", severity="ERROR"))
    assert len(logs) >= 1
    assert any("SQLAlchemyQueuePoolTimeout" in entry["message"] for entry in logs)


def test_mcp_metrics_and_deployments():
    metrics = json.loads(get_service_metrics("checkout-api"))
    assert metrics["metrics"]["status"] == "CRITICAL_SATURATION"

    deploys = json.loads(check_recent_deployments("checkout-api"))
    assert deploys[0]["change_id"] == "CHG-99812"


def test_pydantic_schemas():
    report = RCAReport(
        incident_id="INC-2026-0412",
        executive_summary="Checkout DB pool exhausted after CHG-99812.",
        root_cause_service="checkout-api",
        root_cause_analysis="Synchronous lock check held DB connections until QueuePool limit 35 saturated.",
        correlated_change_id="CHG-99812",
        healthy_services_verified=["payment-gateway-adapter"],
        evidence_trail=[],
        matched_sop_id="SOP-OPS-104",
        immediate_remediation_steps=["Rollback CHG-99812"],
        preventive_actions=["Add DB pool saturation alert at 80%"],
        confidence_score=0.96,
    )
    assert report.confidence_score == 0.96

    judge = JudgeEvaluation(
        groundedness_score=0.98,
        verdict="PASS",
        hallucinations_detected=[],
        critique_summary="All claims verified against raw logs.",
    )
    assert judge.verdict == "PASS"
