from abc import ABC, abstractmethod
import time
from typing import List, Dict, Any, Optional

COMMON_STOP_WORDS = {
    "what", "when", "where", "which", "who", "whom", "this", "that",
    "there", "their", "causes", "explain", "does", "have", "with", "from", "about",
}

class RetrievalResult:
    """Standardized output returned by every RAG strategy."""

    def __init__(
        self,
        strategy_name: str,
        answer: str,
        retrieved_chunks: List[Dict[str, Any]],
        citations: List[Dict[str, Any]],
        retrieval_latency_ms: float = 0.0,
        generation_latency_ms: float = 0.0,
        token_usage: Optional[Dict[str, Any]] = None,
        warnings: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.strategy_name = strategy_name
        self.answer = answer
        self.retrieved_chunks = retrieved_chunks
        self.citations = citations
        self.retrieval_latency_ms = retrieval_latency_ms
        self.generation_latency_ms = generation_latency_ms
        self.total_latency_ms = retrieval_latency_ms + generation_latency_ms
        self.token_usage = token_usage or {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "cost_usd": 0.0}
        self.warnings = warnings or []
        self.metadata = metadata or {}

class BaseRAGStrategy(ABC):
    """Base class for all RAG strategies with shared citation, token, and pipeline helpers."""

    @staticmethod
    def build_token_usage(llm_resp: Any) -> Dict[str, Any]:
        return {
            "input_tokens": llm_resp.input_tokens if llm_resp else 0,
            "output_tokens": llm_resp.output_tokens if llm_resp else 0,
            "total_tokens": llm_resp.total_tokens if llm_resp else 0,
            "cost_usd": llm_resp.estimated_cost_usd if llm_resp else 0.0,
        }

    @staticmethod
    def build_citations(retrieved: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        citations = []
        seen = set()
        for item in retrieved:
            key = (item["source_id"], item.get("page_number"), item.get("timestamp"))
            if key not in seen:
                seen.add(key)
                citations.append({
                    "source_id": item["source_id"],
                    "source_name": item["source_name"],
                    "source_type": item["source_type"],
                    "chunk_id": item["chunk_id"],
                    "page_number": item.get("page_number"),
                    "timestamp": item.get("timestamp"),
                    "snippet": item.get("snippet") or item["text"][:150],
                })
        return citations

    def run_standard_pipeline(self, strategy_name: str, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        """Execute retrieve -> generate -> package citations & timings."""
        t0 = time.time()
        retrieved = self.retrieve(question, knowledge_base_id, config)
        retrieval_ms = (time.time() - t0) * 1000

        t1 = time.time()
        gen_result = self.generate(question, retrieved, config)
        generation_ms = (time.time() - t1) * 1000

        return RetrievalResult(
            strategy_name=strategy_name,
            answer=gen_result["answer"],
            retrieved_chunks=retrieved,
            citations=self.build_citations(retrieved),
            retrieval_latency_ms=retrieval_ms,
            generation_latency_ms=generation_ms,
            token_usage=self.build_token_usage(gen_result.get("llm_response")),
        )

    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Retrieve relevant context chunks for the question."""
        raise NotImplementedError

    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a grounded answer using the retrieved context."""
        raise NotImplementedError

    @abstractmethod
    def run(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        """Execute the end-to-end retrieval and generation pipeline."""
        pass
