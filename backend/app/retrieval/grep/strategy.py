import re
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.database.models import ChunkModel, SourceModel
from app.indexing.lexical_index import lexical_index_service
from app.generation.llm_client import llm_client
from app.generation.prompts import GREP_RAG_SYSTEM_PROMPT
from app.retrieval.interfaces.strategy import BaseRAGStrategy, RetrievalResult, COMMON_STOP_WORDS

class GrepRAGStrategy(BaseRAGStrategy):
    def __init__(self, db: Session):
        self.db = db

    def _extract_search_terms(self, question: str) -> List[str]:
        quoted = re.findall(r'"([^"]+)"', question)
        words = re.findall(r"\b[A-Za-z0-9_\-\.]{3,}\b", question)
        unquoted = [w for w in words if w.lower() not in COMMON_STOP_WORDS]
        combined = quoted + unquoted
        return combined[:5] if combined else [question[:30]]

    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        terms = self._extract_search_terms(question)
        max_matches = config.get("max_grep_matches", 10)
        raw_matches = lexical_index_service.search(knowledge_base_id, terms, max_results=max_matches)

        enriched = []
        for m in raw_matches:
            source = self.db.query(SourceModel).filter(SourceModel.id == m["source_id"]).first()
            chunk = self.db.query(ChunkModel).filter(ChunkModel.id == m["chunk_id"]).first()

            enriched.append({
                "chunk_id": m["chunk_id"],
                "source_id": m["source_id"],
                "source_name": source.source_name if source else "Unknown Source",
                "source_type": source.source_type if source else "document",
                "text": m["text"],
                "score": m["score"],
                "matched_term": m["matched_term"],
                "snippet": m["snippet"],
                "page_number": chunk.page_number if chunk else None,
                "timestamp": chunk.start_timestamp if chunk else None,
            })
        return enriched

    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        if not retrieved_context:
            return {
                "answer": "No exact lexical matches found in the knowledge base for the search terms.",
                "llm_response": None,
            }

        context_blocks = []
        for i, c in enumerate(retrieved_context, 1):
            block = f"[Match {i}: {c['source_name']} (Term: '{c.get('matched_term')}')]"
            if c.get("page_number"):
                block += f" [Page {c['page_number']}]"
            block += f"\nSnippet: {c.get('snippet', '')}\nText: {c['text']}"
            context_blocks.append(block)

        full_context = "\n\n---\n\n".join(context_blocks)
        user_prompt = f"Lexical Matches Context:\n{full_context}\n\nQuestion: {question}"

        llm_resp = llm_client.generate(
            system_prompt=GREP_RAG_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=config.get("temperature", 0.1),
        )

        return {
            "answer": llm_resp.content,
            "llm_response": llm_resp,
        }

    def run(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        return self.run_standard_pipeline("grep", question, knowledge_base_id, config)
