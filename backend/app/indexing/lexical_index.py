import re
import shutil
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional
from app.core.config import settings

class LexicalIndexService:
    def __init__(self):
        self.base_dir = Path(settings.EXTRACTED_DIR)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.rg_path = settings.RIPGREP_PATH

    def _kb_dir(self, kb_id: str) -> Path:
        kb_path = self.base_dir / kb_id
        kb_path.mkdir(parents=True, exist_ok=True)
        return kb_path

    def upsert_chunks(self, kb_id: str, source_id: str, chunks: List[Any]):
        kb_dir = self._kb_dir(kb_id)
        # Remove any existing chunk files for this source
        for existing_file in kb_dir.glob(f"{source_id}_*.txt"):
            try:
                existing_file.unlink()
            except Exception:
                pass

        for chk in chunks:
            chunk_id = chk.id if hasattr(chk, "id") else chk.get("id", "")
            text = chk.text if hasattr(chk, "text") else chk.get("text", "")
            file_name = f"{source_id}_{chunk_id}.txt"
            target_path = kb_dir / file_name

            # Store header with metadata so grepping matches and retrieves chunk_id/source_id
            header = f"# CHUNK_ID: {chunk_id}\n# SOURCE_ID: {source_id}\n# KB_ID: {kb_id}\n\n"
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(header + text)

    def search(self, kb_id: str, terms: List[str], max_results: int = 10) -> List[Dict[str, Any]]:
        """Search strictly within the KB's directory using ripgrep or python fallback."""
        kb_dir = self._kb_dir(kb_id)
        if not list(kb_dir.glob("*.txt")):
            return []

        results = []
        seen_chunks = set()

        # Sanitize search terms
        safe_terms = []
        for t in terms:
            clean = re.sub(r"[^\w\s\-\.\:\/]", "", t).strip()
            if len(clean) >= 2 and len(clean) <= 60:
                safe_terms.append(clean)

        if not safe_terms:
            return []

        # Try executing ripgrep safely if available
        rg_available = False
        try:
            p = subprocess.run([self.rg_path, "--version"], capture_output=True, text=True, timeout=2)
            if p.returncode == 0:
                rg_available = True
        except Exception:
            rg_available = False

        if rg_available:
            for term in safe_terms:
                try:
                    cmd = [
                        self.rg_path,
                        "-i",  # case-insensitive
                        "-m", "5",  # max 5 matches per file
                        "-C", "2",  # 2 lines of context
                        "--no-heading",
                        term,
                        str(kb_dir),
                    ]
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                    for line in proc.stdout.splitlines():
                        # Handle both Unix paths and Windows drive-letter paths (e.g. C:\path\file.txt:12:text)
                        m = re.match(r"^((?:[A-Za-z]:)?[^:]+):(\d+:)?(.*)$", line)
                        if m:
                            filepath = m.group(1)
                            match_text = m.group(3)
                            chunk_info = self._parse_chunk_file(filepath)
                            if chunk_info and chunk_info["chunk_id"] not in seen_chunks:
                                seen_chunks.add(chunk_info["chunk_id"])
                                results.append({
                                    "chunk_id": chunk_info["chunk_id"],
                                    "source_id": chunk_info["source_id"],
                                    "text": chunk_info["text"],
                                    "matched_term": term,
                                    "snippet": match_text.strip(),
                                    "score": 1.0,
                                })
                                if len(results) >= max_results:
                                    return results
                except Exception:
                    break

        # Fallback to python text search if ripgrep was unavailable or returned nothing
        if len(results) < max_results:
            for fpath in kb_dir.glob("*.txt"):
                chunk_info = self._parse_chunk_file(str(fpath))
                if not chunk_info or chunk_info["chunk_id"] in seen_chunks:
                    continue
                content_lower = chunk_info["text"].lower()
                for term in safe_terms:
                    if term.lower() in content_lower:
                        seen_chunks.add(chunk_info["chunk_id"])
                        results.append({
                            "chunk_id": chunk_info["chunk_id"],
                            "source_id": chunk_info["source_id"],
                            "text": chunk_info["text"],
                            "matched_term": term,
                            "snippet": chunk_info["text"][:200],
                            "score": 0.9,
                        })
                        break
                if len(results) >= max_results:
                    break

        return results[:max_results]

    def _parse_chunk_file(self, filepath: str) -> Optional[Dict[str, str]]:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
            chunk_id = ""
            source_id = ""
            text_lines = []
            for line in lines:
                if line.startswith("# CHUNK_ID:"):
                    chunk_id = line.replace("# CHUNK_ID:", "").strip()
                elif line.startswith("# SOURCE_ID:"):
                    source_id = line.replace("# SOURCE_ID:", "").strip()
                elif line.startswith("# KB_ID:"):
                    continue
                else:
                    text_lines.append(line)
            return {
                "chunk_id": chunk_id,
                "source_id": source_id,
                "text": "".join(text_lines).strip(),
            }
        except Exception:
            return None

    def delete_source(self, kb_id: str, source_id: str):
        kb_dir = self._kb_dir(kb_id)
        for fpath in kb_dir.glob(f"{source_id}_*.txt"):
            try:
                fpath.unlink()
            except Exception:
                pass

    def delete_knowledge_base(self, kb_id: str):
        kb_dir = self.base_dir / kb_id
        if kb_dir.exists():
            shutil.rmtree(kb_dir, ignore_errors=True)

lexical_index_service = LexicalIndexService()
