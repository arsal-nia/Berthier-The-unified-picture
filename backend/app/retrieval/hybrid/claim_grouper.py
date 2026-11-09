import math
from typing import List, Dict, Any, Set
from app.generation.llm_client import llm_client

class ClaimGroup:
    def __init__(self, canonical_text: str, branch: str, supporting_chunk_ids: List[str], citations: List[str]):
        self.canonical_text = canonical_text
        self.branches: Set[str] = {branch}
        self.raw_statements: List[str] = [canonical_text]
        self.supporting_chunk_ids: Set[str] = set(supporting_chunk_ids)
        self.citations: Set[str] = set(citations)
        self.disagreements: List[str] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "canonical_text": self.canonical_text,
            "branches": sorted(list(self.branches)),
            "supporting_chunk_ids": list(self.supporting_chunk_ids),
            "citations": list(self.citations),
            "disagreements": "; ".join(self.disagreements) if self.disagreements else None,
        }

class ClaimGrouper:
    def __init__(self, similarity_threshold: float = 0.82):
        self.similarity_threshold = similarity_threshold

    def _cosine_sim(self, v1: List[float], v2: List[float]) -> float:
        dot = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(b * b for b in v2))
        return dot / (norm1 * norm2) if norm1 > 0 and norm2 > 0 else 0.0

    def group_claims(self, branch_claims: List[Dict[str, Any]]) -> List[ClaimGroup]:
        """
        Takes list of dicts:
        [{
           "branch": "vector",
           "claims": ["regularization reduces overfitting"],
           "chunk_ids": ["chk_1"],
           "citations": ["Source: paper.pdf"]
        }, ...]
        Returns merged ClaimGroups with deduplication and provenance retained.
        """
        groups: List[ClaimGroup] = []
        embeddings_cache = {}

        for item in branch_claims:
            branch = item["branch"]
            claims = item["claims"]
            chunk_ids = item.get("chunk_ids", [])
            citations = item.get("citations", [])

            for claim in claims:
                if not claim:
                    continue
                emb = llm_client.get_embedding(claim)

                matched_group = None
                best_sim = 0.0

                for group in groups:
                    group_emb = embeddings_cache[group.canonical_text]
                    sim = self._cosine_sim(emb, group_emb)
                    if sim > self.similarity_threshold and sim > best_sim:
                        best_sim = sim
                        matched_group = group

                if matched_group:
                    matched_group.branches.add(branch)
                    matched_group.raw_statements.append(claim)
                    matched_group.supporting_chunk_ids.update(chunk_ids)
                    matched_group.citations.update(citations)
                else:
                    new_group = ClaimGroup(
                        canonical_text=claim,
                        branch=branch,
                        supporting_chunk_ids=chunk_ids,
                        citations=citations,
                    )
                    groups.append(new_group)
                    embeddings_cache[claim] = emb

        return groups

claim_grouper = ClaimGrouper()
