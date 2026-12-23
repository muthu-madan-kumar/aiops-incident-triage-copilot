import os
import sys
import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple
from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from rag.runbook_retriever import RunbookRetriever
from agent.schemas import RCAReport, JudgeEvaluation
from agent.judge_eval import RCAJudgeEvaluator

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MCP_SERVER_SCRIPT = PROJECT_ROOT / "mcp_server" / "telemetry_server.py"


class AIOpsTriageCopilot:
    """End-to-end Agentic AIOps Copilot combining MCP telemetry tools, Agentic RAG, and LLM-as-a-Judge."""

    def __init__(self, on_step: Callable[[str], None] | None = None):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or api_key == "your_gemini_api_key_here":
            raise ValueError("Please set a valid GEMINI_API_KEY in your .env file.")
        self.client = genai.Client(api_key=api_key)
        self.primary_model = os.getenv("PRIMARY_MODEL", "gemini-3.8-flash")
        self.retriever = RunbookRetriever()
        self.judge = RCAJudgeEvaluator()
        self.on_step = on_step or (lambda msg: None)

    def _build_gemini_tool_declarations(self, mcp_tools: list) -> types.Tool:
        declarations = []
        for tool in mcp_tools:
            schema = tool.input_schema or {"type": "object", "properties": {}}
            # Clean JSON schema keys that Gemini FunctionDeclaration doesn't need
            clean_schema = {
                "type": "object",
                "properties": schema.get("properties", {}),
                "required": schema.get("required", []),
            }
            declarations.append(
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or f"MCP tool {tool.name}",
                    parameters=clean_schema,
                )
            )

        # Add Agentic RAG Runbook Search tool alongside MCP tools
        declarations.append(
            types.FunctionDeclaration(
                name="search_sop_runbooks",
                description=(
                    "Search enterprise SOP runbooks using hybrid semantic + keyword RAG. "
                    "Call this AFTER inspecting logs/metrics so you can match exact error signatures to remediation protocols."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Error messages, service names, and failure symptoms to look up in SOPs",
                        }
                    },
                    "required": ["query"],
                },
            )
        )
        return types.Tool(function_declarations=declarations)

    async def investigate_incident(
        self, incident_id: str, max_turns: int = 8
    ) -> Tuple[RCAReport, JudgeEvaluation, List[Dict[str, Any]]]:
        """Connects to MCP server, runs autonomous investigation, synthesizes RCA, and validates via Judge."""
        server_params = StdioServerParameters(
            command=sys.executable,
            args=[str(MCP_SERVER_SCRIPT)],
            env=os.environ.copy(),
        )

        evidence_log: List[Dict[str, Any]] = []

        self.on_step(f"[MCP] Spawning Telemetry MCP Server subprocess & connecting via stdio...")
        async with stdio_client(server_params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                gemini_tools = self._build_gemini_tool_declarations(tools_resp.tools)
                self.on_step(
                    f"[MCP] Connected! Discovered {len(tools_resp.tools)} MCP tools + Agentic RAG retriever."
                )

                system_instruction = (
                    "You are a Principal Forward Deployed AIOps Engineer investigating a production incident.\n"
                    "Follow a disciplined SRE triage methodology:\n"
                    "1. Fetch the incident details first using get_incident_details.\n"
                    "2. Inspect logs (etch_service_logs) and runtime metrics (get_service_metrics) for ALL affected services—do NOT stop at the ingress symptom; trace downstream to find the true root cause and verify which services are healthy.\n"
                    "3. Check check_recent_deployments on suspect services to identify change-induced regressions.\n"
                    "4. Query search_sop_runbooks using the specific error signatures you uncovered.\n"
                    "5. Once you have complete factual evidence, summarize your findings clearly so a structured RCA can be compiled."
                )

                contents: List[types.Content] = [
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_text(
                                text=f"Investigate production incident {incident_id} and determine the root cause and remediation plan."
                            )
                        ],
                    )
                ]

                for turn in range(1, max_turns + 1):
                    response = self.client.models.generate_content(
                        model=self.primary_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            tools=[gemini_tools],
                            temperature=0.1,
                        ),
                    )

                    candidate = response.candidates[0]
                    contents.append(candidate.content)

                    function_calls = [
                        part.function_call
                        for part in candidate.content.parts
                        if part.function_call is not None
                    ]

                    if not function_calls:
                        self.on_step(f"[Agent] Investigation complete after {turn} reasoning steps.")
                        break

                    tool_response_parts = []
                    for fc in function_calls:
                        fn_name = fc.name
                        fn_args = dict(fc.args) if fc.args else {}
                        self.on_step(f"[Tool Call] {fn_name}({json.dumps(fn_args)})")

                        if fn_name == "search_sop_runbooks":
                            rag_hits = self.retriever.search(fn_args.get("query", ""), top_k=2)
                            result_str = json.dumps(rag_hits, indent=2)
                        else:
                            mcp_result = await session.call_tool(fn_name, arguments=fn_args)
                            result_str = "\n".join(
                                c.text for c in mcp_result.content if hasattr(c, "text")
                            )

                        evidence_log.append({
                            "tool": fn_name,
                            "args": fn_args,
                            "output": result_str,
                        })

                        tool_response_parts.append(
                            types.Part.from_function_response(
                                name=fn_name,
                                response={"result": result_str},
                            )
                        )

                    contents.append(types.Content(role="user", parts=tool_response_parts))

                # Step 2: Synthesize strict Pydantic RCAReport + LLM-as-a-Judge Verification Loop
                draft_rca, evaluation = self._synthesize_and_verify(incident_id, evidence_log)
                return draft_rca, evaluation, evidence_log

    def _synthesize_and_verify(
        self, incident_id: str, evidence_log: List[Dict[str, Any]], max_retries: int = 2
    ) -> Tuple[RCAReport, JudgeEvaluation]:
        critique_feedback = ""

        for attempt in range(1, max_retries + 2):
            self.on_step(f"[Synthesis] Generating structured Pydantic RCA Report (attempt {attempt})...")
            synthesis_prompt = (
                f"Compile a formal, strictly grounded Root Cause Analysis (RCA) report for {incident_id} "
                "using ONLY the raw telemetry and SOP evidence below. Do not invent metrics, commands, or IDs.\n\n"
                f"RAW EVIDENCE:\n{json.dumps(evidence_log, indent=2)}"
            )
            if critique_feedback:
                synthesis_prompt += (
                    f"\n\nPREVIOUS JUDGE AUDIT FAILED. Fix these exact issues:\n{critique_feedback}"
                )

            rca_resp = self.client.models.generate_content(
                model=self.primary_model,
                contents=synthesis_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=RCAReport,
                    temperature=0.0,
                ),
            )
            draft_rca = RCAReport.model_validate_json(rca_resp.text)

            self.on_step("[Guardrail] Running LLM-as-a-Judge hallucination & groundedness audit...")
            evaluation = self.judge.evaluate(evidence_log, draft_rca)
            self.on_step(
                f"[Judge Verdict] {evaluation.verdict} (Groundedness: {evaluation.groundedness_score:.2f})"
            )

            if evaluation.verdict == "PASS":
                return draft_rca, evaluation

            critique_feedback = (
                f"Critique: {evaluation.critique_summary}\n"
                f"Hallucinations flagged: {evaluation.hallucinations_detected}"
            )

        return draft_rca, evaluation
