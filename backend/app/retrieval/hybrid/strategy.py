from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.core.config import settings
from app.retrieval.interfaces.strategy import BaseRAGStrategy, RetrievalResult
from app.retrieval.vector.strategy import VectorRAGStrategy
from app.retrieval.graph.strategy import GraphRAGStrategy
from app.retrieval.grep.strategy import GrepRAGStrategy
from app.retrieval.hybrid.claim_extractor import claim_extractor
from app.retrieval.hybrid.claim_grouper import claim_grouper
from app.generation.llm_client import llm_client
from app.generation.prompts import HYBRID_SYNTHESIS_SYSTEM_PROMPT

class HybridRAGStrategy(BaseRAGStrategy):
    def __init__(self, db: Session):
        self.db = db
        self.vector_strategy = VectorRAGStrategy(db)
        self.graph_strategy = GraphRAGStrategy(db)
        self.grep_strategy = GrepRAGStrategy(db)

    def retrieve(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        # In answer-level fusion, retrieval happens during branch execution
        return []

    def generate(self, question: str, retrieved_context: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
        # Handled in run()
        return {}

    def _execute_branch(self, strategy: BaseRAGStrategy, name: str, question: str, kb_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.time()
        try:
            res = strategy.run(question, kb_id, config)
            return {"strategy": name, "success": True, "result": res, "latency_ms": (time.time() - t0) * 1000, "error": None}
        except Exception as e:
            return {"strategy": name, "success": False, "result": None, "latency_ms": (time.time() - t0) * 1000, "error": str(e)}

    def run(self, question: str, knowledge_base_id: str, config: Dict[str, Any]) -> RetrievalResult:
        total_start = time.time()

        # Step 1: Run three base branches concurrently
        branch_results = {}
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(self._execute_branch, self.vector_strategy, "vector", question, knowledge_base_id, config): "vector",
                executor.submit(self._execute_branch, self.graph_strategy, "graph", question, knowledge_base_id, config): "graph",
                executor.submit(self._execute_branch, self.grep_strategy, "grep", question, knowledge_base_id, config): "grep",
            }
            for f in as_completed(futures):
                data = f.result()
                branch_results[data["strategy"]] = data

        warnings = []
        branch_summaries = []
        successful_branches = []

        total_input_tokens = 0
        total_output_tokens = 0
        total_retrieval_ms = 0.0
        total_branch_gen_ms = 0.0

        for b_name in ["vector", "graph", "grep"]:
            b_data = branch_results.get(b_name, {})
            if b_data.get("success"):
                res: RetrievalResult = b_data["result"]
                successful_branches.append((b_name, res))
                tok = res.token_usage or {}
                total_input_tokens += tok.get("input_tokens", 0)
                total_output_tokens += tok.get("output_tokens", 0)
                total_retrieval_ms = max(total_retrieval_ms, res.retrieval_latency_ms)
                total_branch_gen_ms = max(total_branch_gen_ms, res.generation_latency_ms)
                branch_summaries.append({
                    "strategy": b_name,
                    "status": "success",
                    "latency_ms": round(b_data["latency_ms"], 2),
                    "evidence_count": len(res.retrieved_chunks),
                    "answer_preview": res.answer[:120] + "...",
                    "error": None,
                })
            else:
                err_msg = b_data.get("error", "Unknown error")
                warnings.append(f"Branch '{b_name}' failed: {err_msg}")
                branch_summaries.append({
                    "strategy": b_name,
                    "status": "failed",
                    "latency_ms": round(b_data.get("latency_ms", 0.0), 2),
                    "evidence_count": 0,
                    "answer_preview": None,
                    "error": err_msg,
                })

        # Strict mode check
        if settings.HYBRID_FUSION_MODE == "strict" and len(successful_branches) < 3:
            raise RuntimeError(f"Hybrid RAG strict mode failed due to failed branches: {'; '.join(warnings)}")

        if not successful_branches:
            return RetrievalResult(
                strategy_name="hybrid",
                answer="Hybrid RAG execution failed because all base retrieval branches encountered errors.",
                retrieved_chunks=[],
                citations=[],
                retrieval_latency_ms=total_retrieval_ms,
                generation_latency_ms=0.0,
                warnings=warnings,
                metadata={"branch_summaries": branch_summaries},
            )

        # Step 2 & 3: Extract and normalize claims
        branch_claims_payload = []
        combined_chunks = []
        combined_citations = []
        seen_chunks = set()

        for b_name, res in successful_branches:
            claims = claim_extractor.extract_claims(res.answer, b_name)
            chunk_ids = [c["chunk_id"] for c in res.retrieved_chunks]
            cites = [f"{c['source_name']}" for c in res.citations]
            branch_claims_payload.append({
                "branch": b_name,
                "claims": claims,
                "chunk_ids": chunk_ids,
                "citations": cites,
            })
            for c in res.retrieved_chunks:
                if c["chunk_id"] not in seen_chunks:
                    seen_chunks.add(c["chunk_id"])
                    combined_chunks.append(c)
            for cite in res.citations:
                combined_citations.append(cite)

        # Step 4: Semantic claim grouping & deduplication
        grouped_claims = claim_grouper.group_claims(branch_claims_payload)

        # Step 5: LLM Synthesis
        synth_t0 = time.time()
        claims_text = []
        for i, g in enumerate(grouped_claims, 1):
            branches_str = ", ".join(g.branches)
            cites_str = ", ".join(g.citations) if g.citations else "Knowledge Base"
            claims_text.append(f"Claim {i} (from: {branches_str} | citations: {cites_str}):\n{g.canonical_text}")

        passages_text = []
        for i, chk in enumerate(combined_chunks[:8], 1):
            passages_text.append(f"[Evidence {i}: {chk.get('source_name', 'Source')}]\n{chk.get('text', '')}")

        synth_user_prompt = (
            f"Question:\n{question}\n\n"
            f"Deduplicated Factual Claims:\n" + ("\n\n".join(claims_text) if claims_text else "No specific claims extracted.") + "\n\n"
            f"Supporting Passages:\n" + ("\n\n---\n\n".join(passages_text) if passages_text else "None") + "\n\n"
            f"Warnings or Missing Branches:\n" + ("; ".join(warnings) if warnings else "None")
        )

        llm_synth_resp = llm_client.generate(
            system_prompt=HYBRID_SYNTHESIS_SYSTEM_PROMPT,
            user_prompt=synth_user_prompt,
            temperature=config.get("temperature", 0.1),
        )
        synth_ms = (time.time() - synth_t0) * 1000

        total_input_tokens += llm_synth_resp.input_tokens
        total_output_tokens += llm_synth_resp.output_tokens
        total_tokens = total_input_tokens + total_output_tokens
        cost = (total_input_tokens * 0.00000015) + (total_output_tokens * 0.00000060)

        # Deduplicate citations
        unique_citations = []
        seen_cites = set()
        for c in combined_citations:
            ck = (c["source_id"], c.get("page_number"))
            if ck not in seen_cites:
                seen_cites.add(ck)
                unique_citations.append(c)

        claims_summary = [g.to_dict() for g in grouped_claims]

        return RetrievalResult(
            strategy_name="hybrid",
            answer=llm_synth_resp.content,
            retrieved_chunks=combined_chunks,
            citations=unique_citations,
            retrieval_latency_ms=total_retrieval_ms,
            generation_latency_ms=total_branch_gen_ms + synth_ms,
            token_usage={
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "total_tokens": total_tokens,
                "cost_usd": round(cost, 6),
            },
            warnings=warnings,
            metadata={
                "branch_summaries": branch_summaries,
                "claims": claims_summary,
                "claim_count_before": sum(len(b["claims"]) for b in branch_claims_payload),
                "claim_count_after": len(grouped_claims),
            },
        )
