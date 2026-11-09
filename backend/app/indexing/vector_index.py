import json
import math
from pathlib import Path
from typing import List, Dict, Any, Optional
from app.core.config import settings
from app.generation.llm_client import llm_client

class VectorRecord:
    def __init__(
        self,
        chunk_id: str,
        source_id: str,
        knowledge_base_id: str,
        vector: List[float],
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.chunk_id = chunk_id
        self.source_id = source_id
        self.knowledge_base_id = knowledge_base_id
        self.vector = vector
        self.text = text
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "source_id": self.source_id,
            "knowledge_base_id": self.knowledge_base_id,
            "vector": self.vector,
            "text": self.text,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "VectorRecord":
        return cls(
            chunk_id=d["chunk_id"],
            source_id=d["source_id"],
            knowledge_base_id=d["knowledge_base_id"],
            vector=d["vector"],
            text=d["text"],
            metadata=d.get("metadata", {}),
        )

class VectorIndexService:
    def __init__(self):
        self.storage_dir = Path(settings.VECTOR_STORE_DIR)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def _kb_file(self, kb_id: str) -> Path:
        return self.storage_dir / f"vectors_{kb_id}.json"

    def _load_kb_vectors(self, kb_id: str) -> List[VectorRecord]:
        fpath = self._kb_file(kb_id)
        if not fpath.exists():
            return []
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                return [VectorRecord.from_dict(item) for item in data]
        except Exception:
            return []

    def _save_kb_vectors(self, kb_id: str, records: List[VectorRecord]):
        fpath = self._kb_file(kb_id)
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump([r.to_dict() for r in records], f)

    def upsert_chunks(self, kb_id: str, source_id: str, chunks: List[Any]):
        """Embed and upsert chunks into the vector store."""
        records = self._load_kb_vectors(kb_id)
        # Filter out existing chunks for this source (incremental refresh)
        records = [r for r in records if r.source_id != source_id]

        for chk in chunks:
            text = chk.text if hasattr(chk, "text") else chk.get("text", "")
            chunk_id = chk.id if hasattr(chk, "id") else chk.get("id", "")
            meta = chk.metadata_dict if hasattr(chk, "metadata_dict") else chk.get("metadata", {})
            vector = llm_client.get_embedding(text)

            records.append(
                VectorRecord(
                    chunk_id=chunk_id,
                    source_id=source_id,
                    knowledge_base_id=kb_id,
                    vector=vector,
                    text=text,
                    metadata=meta,
                )
            )

        self._save_kb_vectors(kb_id, records)

    def search(self, kb_id: str, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        query_vec = llm_client.get_embedding(query)
        records = self._load_kb_vectors(kb_id)
        if not records:
            return []

        scored = []
        for r in records:
            # Cosine similarity
            dot = sum(a * b for a, b in zip(query_vec, r.vector))
            norm_a = math.sqrt(sum(a * a for a in query_vec))
            norm_b = math.sqrt(sum(b * b for b in r.vector))
            sim = dot / (norm_a * norm_b) if norm_a > 0 and norm_b > 0 else 0.0
            scored.append({
                "chunk_id": r.chunk_id,
                "source_id": r.source_id,
                "knowledge_base_id": r.knowledge_base_id,
                "text": r.text,
                "score": round(float(sim), 4),
                "metadata": r.metadata,
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def delete_source(self, kb_id: str, source_id: str):
        records = self._load_kb_vectors(kb_id)
        updated = [r for r in records if r.source_id != source_id]
        self._save_kb_vectors(kb_id, updated)

    def delete_knowledge_base(self, kb_id: str):
        fpath = self._kb_file(kb_id)
        if fpath.exists():
            fpath.unlink()

vector_index_service = VectorIndexService()
