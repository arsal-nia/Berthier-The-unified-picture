from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class RetrievalResult:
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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy_name": self.strategy_name,
            "answer": self.answer,
            "retrieved_chunks": self.retrieved_chunks,
            "citations": self.citations,
            "retrieval_latency_ms": round(self.retrieval_latency_ms, 2),
            "generation_latency_ms": round(self.generation_latency_ms, 2),
            "total_latency_ms": round(self.total_latency_ms, 2),
            "token_usage": self.token_usage,
            "warnings": self.warnings,
            "metadata": self.metadata,
        }

class BaseRAGStrategy(ABC):
    @abstractmethod
    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Retrieve relevant context and chunks for the question."""
        pass

    @abstractmethod
    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a grounded answer using the retrieved context."""
        pass

    @abstractmethod
    def run(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        """Execute the end-to-end retrieval and generation pipeline."""
        pass
