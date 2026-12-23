from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    timestamp_or_source: str = Field(..., description="Timestamp from logs or MCP tool name where evidence was observed")
    service: str = Field(..., description="Microservice or infrastructure component name")
    observation: str = Field(..., description="Exact factual telemetry finding")


class RCAReport(BaseModel):
    incident_id: str = Field(..., description="ITIL Incident ID (e.g., INC-2026-0412)")
    executive_summary: str = Field(..., description="Concise 2-3 sentence summary for Incident Commanders and leadership")
    root_cause_service: str = Field(..., description="Primary service where the fault originated")
    root_cause_analysis: str = Field(..., description="Detailed technical explanation of why the incident occurred")
    correlated_change_id: Optional[str] = Field(None, description="ITIL Change ID (e.g., CHG-99812) if change-induced, else null")
    healthy_services_verified: List[str] = Field(default_factory=list, description="Services checked and confirmed healthy (ruled out)")
    evidence_trail: List[EvidenceItem] = Field(..., description="Chronological or tool-backed telemetry evidence supporting the RCA")
    matched_sop_id: Optional[str] = Field(None, description="SOP runbook identifier matched via Agentic RAG")
    immediate_remediation_steps: List[str] = Field(..., description="Actionable, ordered mitigation steps to restore service and cut MTTR")
    preventive_actions: List[str] = Field(..., description="Long-term architectural or monitoring improvements")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Agent self-assessed diagnostic confidence (0.0 to 1.0)")


class JudgeEvaluation(BaseModel):
    groundedness_score: float = Field(..., ge=0.0, le=1.0, description="Fraction of RCA claims strictly supported by raw MCP tool outputs and SOP chunks")
    verdict: Literal["PASS", "FAIL"] = Field(..., description="PASS if groundedness_score meets threshold and zero critical hallucinations exist")
    hallucinations_detected: List[str] = Field(default_factory=list, description="Any claims, metrics, commands, or IDs not backed by retrieved evidence")
    critique_summary: str = Field(..., description="Brief audit explanation from the LLM-as-a-Judge evaluator")
