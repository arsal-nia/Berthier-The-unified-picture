import re
import time
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.database.models import ChunkModel, SourceModel
from app.indexing.graph_index import graph_index_service
from app.generation.llm_client import llm_client
from app.generation.prompts import GRAPH_RAG_SYSTEM_PROMPT
from app.retrieval.interfaces.strategy import BaseRAGStrategy, RetrievalResult

class GraphRAGStrategy(BaseRAGStrategy):
    def __init__(self, db: Session):
        self.db = db

    def _extract_query_entities(self, question: str) -> List[str]:
        # Extract uppercase terms or noun phrases from question
        words = re.findall(r"\b[A-Za-z0-9_\-]{3,}\b", question)
        stop_words = {"what", "when", "where", "which", "who", "whom", "this", "that", "there", "their", "causes", "explain", "does", "have", "with", "from", "about"}
        entities = [w for w in words if w.lower() not in stop_words]
        return entities[:5] if entities else ["Entity"]

    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        entities = self._extract_query_entities(question)
        max_depth = config.get("graph_depth", 2)
        graph_data = graph_index_service.traverse(knowledge_base_id, entities, max_depth=max_depth)

        chunk_ids = graph_data.get("supporting_chunk_ids", [])
        retrieved_chunks = []

        # If chunk IDs found via provenance, fetch from database
        if chunk_ids:
            chunks = self.db.query(ChunkModel).filter(ChunkModel.id.in_(chunk_ids)).all()
            for chk in chunks:
                source = self.db.query(SourceModel).filter(SourceModel.id == chk.source_id).first()
                retrieved_chunks.append({
                    "chunk_id": chk.id,
                    "source_id": chk.source_id,
                    "source_name": source.source_name if source else "Unknown Source",
                    "source_type": source.source_type if source else "document",
                    "text": chk.text,
                    "page_number": chk.page_number,
                    "timestamp": chk.start_timestamp,
                    "score": 1.0,
                    "provenance": {"graph_triples": graph_data.get("triples", [])[:5]},
                })

        # If graph has triples but no chunk mappings, build synthetic evidence item
        if not retrieved_chunks and graph_data.get("triples"):
            trip_summary = "; ".join([f"{t['source']} -[{t['relationship']}]-> {t['target']}" for t in graph_data["triples"][:5]])
            retrieved_chunks.append({
                "chunk_id": "graph_synthesized",
                "source_id": "graph_knowledge",
                "source_name": "Knowledge Graph",
                "source_type": "graph",
                "text": f"Identified entity connections: {trip_summary}",
                "score": 0.9,
                "provenance": {"triples": graph_data["triples"]},
            })

        return retrieved_chunks

    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        if not retrieved_context:
            return {
                "answer": "No entity relationships or supporting graph evidence found in the knowledge base.",
                "llm_response": None,
            }

        context_blocks = []
        for i, c in enumerate(retrieved_context, 1):
            prov = c.get("provenance", {})
            triples = prov.get("graph_triples") or prov.get("triples") or []
            trip_str = " | ".join([f"{t.get('source')} -[{t.get('relationship')}]-> {t.get('target')}" for t in triples]) if triples else ""
            block = f"[Graph Evidence {i}: {c['source_name']}]"
            if trip_str:
                block += f"\nGraph Relations: {trip_str}"
            block += f"\nPassage: {c['text']}"
            context_blocks.append(block)

        full_context = "\n\n---\n\n".join(context_blocks)
        user_prompt = f"Graph Context:\n{full_context}\n\nQuestion: {question}"

        llm_resp = llm_client.generate(
            system_prompt=GRAPH_RAG_SYSTEM_PROMPT,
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

        citations = []
        seen = set()
        for item in retrieved:
            key = (item["source_id"], item.get("page_number"))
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
            strategy_name="graph",
            answer=gen_result["answer"],
            retrieved_chunks=retrieved,
            citations=citations,
            retrieval_latency_ms=retrieval_ms,
            generation_latency_ms=generation_ms,
            token_usage=token_usage,
        )
