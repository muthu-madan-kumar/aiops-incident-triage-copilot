import os
import re
from pathlib import Path
from typing import List, Dict, Any
import numpy as np
from dotenv import load_dotenv
from google import genai

load_dotenv()

RUNBOOKS_DIR = Path(__file__).resolve().parent.parent / "data" / "runbooks"


class RunbookRetriever:
    """Lightweight Hybrid RAG retriever (Gemini Embeddings + Lexical Boost) over SOP Runbooks."""

    def __init__(self, embedding_model: str = "gemini-embedding-001"):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or api_key == "your_gemini_api_key_here":
            raise ValueError("Please set a valid GEMINI_API_KEY in your .env file.")
        self.client = genai.Client(api_key=api_key)
        self.embedding_model = embedding_model
        self.chunks: List[Dict[str, Any]] = []
        self.embeddings: np.ndarray | None = None
        self._index_runbooks()

    def _chunk_markdown(self, file_path: Path) -> List[Dict[str, Any]]:
        text = file_path.read_text(encoding="utf-8")
        # Split by level-2 markdown headings while keeping document title context
        lines = text.splitlines()
        doc_title = lines[0].lstrip("# ").strip() if lines else file_path.name
        sections = re.split(r"(?=^##\s+)", text, flags=re.MULTILINE)

        parsed = []
        for idx, section in enumerate(sections):
            cleaned = section.strip()
            if not cleaned:
                continue
            parsed.append({
                "chunk_id": f"{file_path.stem}#sec-{idx}",
                "source_file": file_path.name,
                "doc_title": doc_title,
                "content": f"[{doc_title}]\n{cleaned}",
            })
        return parsed

    def _embed_texts(self, texts: List[str]) -> np.ndarray:
        response = self.client.models.embed_content(
            model=self.embedding_model,
            contents=texts,
        )
        vectors = np.array([e.values for e in response.embeddings], dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-10
        return vectors / norms

    def _index_runbooks(self) -> None:
        if not RUNBOOKS_DIR.exists():
            return
        for md_file in sorted(RUNBOOKS_DIR.glob("*.md")):
            self.chunks.extend(self._chunk_markdown(md_file))

        if self.chunks:
            texts = [c["content"] for c in self.chunks]
            self.embeddings = self._embed_texts(texts)

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Retrieve top-k SOP runbook sections combining semantic similarity and exact term boost."""
        if not self.chunks or self.embeddings is None:
            return []

        query_vec = self._embed_texts([query])[0]
        semantic_scores = self.embeddings @ query_vec

        query_terms = set(re.findall(r"[a-zA-Z0-9_-]{3,}", query.lower()))
        results = []
        for idx, chunk in enumerate(self.chunks):
            doc_terms = set(re.findall(r"[a-zA-Z0-9_-]{3,}", chunk["content"].lower()))
            overlap = len(query_terms & doc_terms) / max(len(query_terms), 1)
            hybrid_score = float(0.8 * semantic_scores[idx] + 0.2 * overlap)
            results.append({
                **chunk,
                "score": round(hybrid_score, 4),
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]
