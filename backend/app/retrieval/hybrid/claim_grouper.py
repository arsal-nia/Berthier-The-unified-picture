import math
import re
from typing import List, Dict, Any, Set
from app.generation.llm_client import llm_client

_NEGATION_WORDS = {
    "not", "no", "never", "neither", "nor", "none", "nothing", "nowhere",
    "without", "cannot", "can't", "don't", "doesn't", "didn't", "won't",
    "wouldn't", "shouldn't", "couldn't", "isn't", "aren't", "wasn't",
    "weren't", "hasn't", "haven't", "hadn't",
}

_OPPOSING_TERM_PAIRS = [
    ("increase", "decrease"),
    ("increases", "decreases"),
    ("increased", "decreased"),
    ("increasing", "decreasing"),
    ("higher", "lower"),
    ("more", "less"),
    ("larger", "smaller"),
    ("faster", "slower"),
    ("true", "false"),
    ("enable", "disable"),
    ("enables", "disables"),
    ("enabled", "disabled"),
    ("always", "never"),
    ("reduce", "increase"),
    ("reduces", "increases"),
    ("improve", "worsen"),
    ("improves", "worsens"),
    ("support", "oppose"),
    ("supports", "opposes"),
]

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

    def _claims_disagree(self, claim_a: str, claim_b: str) -> bool:
        """Detect polarity, numeric, or directional conflicts between two topically related claims."""
        tokens_a = set(re.findall(r"[a-z0-9]+(?:'[a-z]+)?", claim_a.lower()))
        tokens_b = set(re.findall(r"[a-z0-9]+(?:'[a-z]+)?", claim_b.lower()))

        if bool(tokens_a & _NEGATION_WORDS) != bool(tokens_b & _NEGATION_WORDS):
            return True

        nums_a = set(re.findall(r"\b\d+(?:\.\d+)?%?", claim_a.lower()))
        nums_b = set(re.findall(r"\b\d+(?:\.\d+)?%?", claim_b.lower()))
        if nums_a and nums_b and nums_a != nums_b:
            return True

        for term_x, term_y in _OPPOSING_TERM_PAIRS:
            if (term_x in tokens_a and term_y in tokens_b) or (term_y in tokens_a and term_x in tokens_b):
                return True

        return False

    @staticmethod
    def _record_disagreement(group: ClaimGroup, note: str) -> None:
        if note not in group.disagreements:
            group.disagreements.append(note)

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
                group_sims = []

                for group in groups:
                    group_emb = embeddings_cache[group.canonical_text]
                    sim = self._cosine_sim(emb, group_emb)
                    group_sims.append((group, sim))
                    if sim > self.similarity_threshold and sim > best_sim:
                        best_sim = sim
                        matched_group = group

                if matched_group:
                    if branch not in matched_group.branches and self._claims_disagree(claim, matched_group.canonical_text):
                        self._record_disagreement(
                            matched_group,
                            f"{branch}: '{claim}' conflicts with '{matched_group.canonical_text}'",
                        )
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
                    for existing_group, sim in group_sims:
                        if sim >= 0.45 and branch not in existing_group.branches and self._claims_disagree(claim, existing_group.canonical_text):
                            self._record_disagreement(
                                existing_group,
                                f"{branch}: '{claim}' conflicts with '{existing_group.canonical_text}'",
                            )
                            existing_branches = ", ".join(sorted(existing_group.branches))
                            self._record_disagreement(
                                new_group,
                                f"{existing_branches}: '{existing_group.canonical_text}' conflicts with '{claim}'",
                            )
                    groups.append(new_group)
                    embeddings_cache[claim] = emb

        return groups

claim_grouper = ClaimGrouper()
