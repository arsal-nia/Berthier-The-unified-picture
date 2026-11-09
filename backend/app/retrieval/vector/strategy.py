import time
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.models import ChunkModel, SourceModel
from app.indexing.vector_index import vector_index_service
from app.generation.llm_client import llm_client
from app.generation.prompts import VECTOR_RAG_SYSTEM_PROMPT
from app.retrieval.interfaces.strategy import BaseRAGStrategy, RetrievalResult

class VectorRAGStrategy(BaseRAGStrategy):
    def __init__(self, db: Session):
        self.db = db

    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        top_k = config.get("top_k", settings.DEFAULT_TOP_K)
        raw_results = vector_index_service.search(knowledge_base_id, question, top_k=top_k)

        # Enrich with source details
        enriched = []
        for r in raw_results:
            source = self.db.query(SourceModel).filter(SourceModel.id == r["source_id"]).first()
            source_name = source.source_name if source else "Unknown Source"
            source_type = source.source_type if source else "document"

            chunk = self.db.query(ChunkModel).filter(ChunkModel.id == r["chunk_id"]).first()
            page = chunk.page_number if chunk else None
            ts = chunk.start_timestamp if chunk else None

            enriched.append({
                "chunk_id": r["chunk_id"],
                "source_id": r["source_id"],
                "source_name": source_name,
                "source_type": source_type,
                "text": r["text"],
                "score": r["score"],
                "page_number": page,
                "timestamp": ts,
                "metadata": r.get("metadata", {}),
            })
        return enriched

    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        if not retrieved_context:
            return {
                "answer": "No relevant context found in the knowledge base to answer this question.",
                "llm_response": None,
            }

        context_blocks = []
        for i, c in enumerate(retrieved_context, 1):
            ref = f"[Source {i}: {c['source_name']}"
            if c.get("page_number"):
                ref += f", Page {c['page_number']}"
            if c.get("timestamp"):
                ref += f", Time {c['timestamp']}"
            ref += "]"
            context_blocks.append(f"{ref}\n{c['text']}")

        full_context = "\n\n---\n\n".join(context_blocks)
        user_prompt = f"Context:\n{full_context}\n\nQuestion: {question}"

        llm_resp = llm_client.generate(
            system_prompt=VECTOR_RAG_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=config.get("temperature", 0.1),
        )

        return {
            "answer": llm_resp.content,
            "llm_response": llm_resp,
        }

    def run(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        t0 = time.time()
        retrieved = self.retrieve(question, knowledge_base_id, config)
        retrieval_ms = (time.time() - t0) * 1000

        t1 = time.time()
        gen_result = self.generate(question, retrieved, config)
        generation_ms = (time.time() - t1) * 1000

        llm_resp = gen_result.get("llm_response")
        token_usage = {
            "input_tokens": llm_resp.input_tokens if llm_resp else 0,
            "output_tokens": llm_resp.output_tokens if llm_resp else 0,
            "total_tokens": llm_resp.total_tokens if llm_resp else 0,
            "cost_usd": llm_resp.estimated_cost_usd if llm_resp else 0.0,
        }

        # Build citations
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
                    "snippet": item["text"][:150],
                })

        return RetrievalResult(
            strategy_name="vector",
            answer=gen_result["answer"],
            retrieved_chunks=retrieved,
            citations=citations,
            retrieval_latency_ms=retrieval_ms,
            generation_latency_ms=generation_ms,
            token_usage=token_usage,
        )
