import argparse
import asyncio
import json
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agent.triage_agent import AIOpsTriageCopilot

console = Console()
app = FastAPI(
    title="AIOps Incident Triage & Automated RCA Copilot",
    description="Enterprise AIOps Copilot powered by MCP Tooling, Agentic RAG, and LLM-as-a-Judge",
    version="1.0.0",
)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "aiops-incident-triage-copilot"}


@app.post("/api/v1/triage/{incident_id}")
async def triage_incident(incident_id: str):
    """Run full MCP + Agentic RAG triage and return verified structured RCA JSON."""
    try:
        copilot = AIOpsTriageCopilot()
        rca, evaluation, evidence = await copilot.investigate_incident(incident_id)
        return {
            "incident_id": incident_id,
            "judge_evaluation": evaluation.model_dump(),
            "rca_report": rca.model_dump(),
            "tool_calls_executed": len(evidence),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/v1/triage/{incident_id}/stream")
async def stream_triage_incident(incident_id: str):
    """Stream real-time MCP investigation steps and final RCA via Server-Sent Events (SSE)."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def push_step(message: str) -> None:
        payload = json.dumps({"type": "step", "message": message})
        queue.put_nowait(f"data: {payload}\n\n")

    async def worker() -> None:
        try:
            copilot = AIOpsTriageCopilot(on_step=push_step)
            rca, evaluation, _ = await copilot.investigate_incident(incident_id)
            final_payload = json.dumps({
                "type": "complete",
                "judge_evaluation": evaluation.model_dump(),
                "rca_report": rca.model_dump(),
            })
            await queue.put(f"data: {final_payload}\n\n")
        except Exception as exc:
            err_payload = json.dumps({"type": "error", "message": str(exc)})
            await queue.put(f"data: {err_payload}\n\n")
        finally:
            await queue.put(None)

    async def event_generator() -> AsyncGenerator[str, None]:
        task = asyncio.create_task(worker())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


async def run_cli(incident_id: str) -> None:
    console.print(
        Panel.fit(
            f"[bold cyan]AIOps Incident Triage & Automated RCA Copilot[/bold cyan]\n"
            f"Target Incident: [bold yellow]{incident_id}[/bold yellow]",
            border_style="cyan",
        )
    )

    copilot = AIOpsTriageCopilot(on_step=lambda msg: console.print(f"  [dim]{msg}[/dim]"))
    rca, evaluation, _ = await copilot.investigate_incident(incident_id)

    # Render Executive RCA Summary Panel
    console.print("\n")
    console.print(
        Panel(
            f"[bold]Root Cause Service:[/bold] [red]{rca.root_cause_service}[/red]\n"
            f"[bold]Correlated Change ID:[/bold] {rca.correlated_change_id or 'None'}\n"
            f"[bold]Matched SOP Runbook:[/bold] {rca.matched_sop_id or 'None'}\n"
            f"[bold]Verified Healthy Services:[/bold] {', '.join(rca.healthy_services_verified) or 'None'}\n\n"
            f"[bold]Executive Summary:[/bold]\n{rca.executive_summary}\n\n"
            f"[bold]Technical Root Cause:[/bold]\n{rca.root_cause_analysis}",
            title=f"[bold green]Verified RCA Report — {rca.incident_id}[/bold green]",
            border_style="green",
        )
    )

    # Render Evidence Trail Table
    evidence_table = Table(title="Telemetry & MCP Evidence Trail", show_lines=True)
    evidence_table.add_column("Source / Timestamp", style="cyan", no_wrap=True)
    evidence_table.add_column("Service", style="magenta")
    evidence_table.add_column("Factual Observation", style="white")
    for item in rca.evidence_trail:
        evidence_table.add_row(item.timestamp_or_source, item.service, item.observation)
    console.print(evidence_table)

    # Render Immediate Remediation Steps
    remediation_text = "\n".join(
        f"{idx}. {step}" for idx, step in enumerate(rca.immediate_remediation_steps, 1)
    )
    console.print(
        Panel(
            remediation_text,
            title="[bold yellow]Immediate Remediation Protocol (MTTR Reduction)[/bold yellow]",
            border_style="yellow",
        )
    )

    # Render LLM-as-a-Judge Guardrail Verdict
    badge_color = "green" if evaluation.verdict == "PASS" else "red"
    console.print(
        Panel(
            f"[bold]Verdict:[/bold] [{badge_color}]{evaluation.verdict}[/{badge_color}]  |  "
            f"[bold]Groundedness Score:[/bold] {evaluation.groundedness_score:.2f}\n"
            f"[bold]Audit Summary:[/bold] {evaluation.critique_summary}",
            title="[bold blue]LLM-as-a-Judge Hallucination Guardrail[/bold blue]",
            border_style=badge_color,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run AIOps Incident Triage Copilot")
    parser.add_argument(
        "--incident-id",
        type=str,
        default="INC-2026-0412",
        help="ITIL Incident ID to investigate (e.g., INC-2026-0412 or INC-2026-0419)",
    )
    args = parser.parse_args()
    asyncio.run(run_cli(args.incident_id))
