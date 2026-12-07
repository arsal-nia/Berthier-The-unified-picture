import json
import re
from typing import List
from app.generation.llm_client import llm_client
from app.generation.prompts import CLAIM_EXTRACTION_SYSTEM_PROMPT

class ClaimExtractor:
    def extract_claims(self, answer_text: str, branch_name: str) -> List[str]:
        if (
            not answer_text
            or "No relevant context" in answer_text
            or "No entity relationships" in answer_text
            or "No exact lexical matches" in answer_text
        ):
            return []

        prompt = f"Extract distinct factual claims from this {branch_name} answer:\n\n{answer_text}"
        resp = llm_client.generate(
            system_prompt=CLAIM_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_format="json",
        )

        try:
            data = json.loads(resp.content)
            if isinstance(data, list):
                return [str(c).strip() for c in data if len(str(c).strip()) > 10]
            if isinstance(data, dict):
                for val in data.values():
                    if isinstance(val, list):
                        return [str(c).strip() for c in val if len(str(c).strip()) > 10]
        except Exception:
            pass

        # Rule-based fallback: sentence splitting
        lines = [l.strip() for l in answer_text.splitlines() if l.strip()]
        claims = []
        for line in lines:
            # Clean leading bullet/numbers
            clean_l = re.sub(r"^[0-9\.\-\*\s]+", "", line).strip()
            # Split sentences
            sentences = re.split(r"(?<=[.!?])\s+", clean_l)
            for s in sentences:
                s_strip = s.strip()
                if len(s_strip) > 15 and not s_strip.lower().startswith("sources referenced"):
                    claims.append(s_strip)
        return claims[:8]

claim_extractor = ClaimExtractor()
