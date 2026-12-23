import os
import json
from dotenv import load_dotenv
from google import genai
from google.genai import types
from agent.schemas import RCAReport, JudgeEvaluation

load_dotenv()


class RCAJudgeEvaluator:
    """Secondary LLM-as-a-Judge evaluator that audits RCA reports against raw MCP & RAG evidence."""

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        self.client = genai.Client(api_key=api_key)
        self.judge_model = os.getenv("JUDGE_MODEL", "gemini-3.8-flash")
        self.threshold = float(os.getenv("GROUNDEDNESS_THRESHOLD", "0.85"))

    def evaluate(self, raw_evidence_log: list[dict], draft_rca: RCAReport) -> JudgeEvaluation:
        system_prompt = (
            "You are a strict AIOps Quality & Hallucination Auditor (LLM-as-a-Judge). "
            "Your job is to verify whether every technical claim, metric, error message, Change ID, "
            "SOP ID, and remediation step in the candidate RCA Report is strictly supported by the "
            "RAW TOOL & RAG EVIDENCE provided.\n"
            f"- Set verdict to 'PASS' ONLY if groundedness_score >= {self.threshold} AND there are zero fabricated facts.\n"
            "- Flag any invented metrics, unverified services, or unsupported commands in hallucinations_detected."
        )

        prompt_payload = {
            "raw_evidence_transcript": raw_evidence_log,
            "candidate_rca_report": draft_rca.model_dump(),
        }

        response = self.client.models.generate_content(
            model=self.judge_model,
            contents=json.dumps(prompt_payload, indent=2),
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=JudgeEvaluation,
                temperature=0.0,
            ),
        )

        evaluation = JudgeEvaluation.model_validate_json(response.text)
        # Enforce deterministic threshold gate in code as well
        if evaluation.groundedness_score < self.threshold or evaluation.hallucinations_detected:
            evaluation.verdict = "FAIL"
        return evaluation
