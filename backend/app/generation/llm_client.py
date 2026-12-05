import hashlib
import json
import logging
import math
import re
import time
from typing import List, Dict, Any, Optional
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

class LLMResponse:
    def __init__(self, content: str, input_tokens: int = 0, output_tokens: int = 0, latency_ms: float = 0.0, model: Optional[str] = None):
        self.content = content
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.latency_ms = latency_ms
        self.model = model

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def estimated_cost_usd(self) -> float:
        # Standard gpt-4o-mini pricing: ~$0.15 / 1M input tokens, ~$0.60 / 1M output tokens
        return (self.input_tokens * 0.00000015) + (self.output_tokens * 0.00000060)

def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    cleaned = cleaned.strip()
    # Strip any leading/trailing prose around a JSON object or array
    match = re.search(r"(\{.*\}|\[.*\])", cleaned, re.DOTALL)
    if match:
        return match.group(1).strip()
    return cleaned


class LLMClient:
    def __init__(self):
        self.api_key = settings.OPENAI_API_KEY
        self.base_url = settings.OPENAI_BASE_URL.rstrip("/")
        self.model = settings.LLM_MODEL
        self.embedding_model = settings.EMBEDDING_MODEL
        self.dim = settings.EMBEDDING_DIMENSION

    def is_live_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.1, response_format: Optional[str] = None) -> LLMResponse:
        t0 = time.time()
        if self.is_live_configured():
            try:
                is_gemini = "generativelanguage.googleapis.com" in self.base_url
                effective_system_prompt = system_prompt
                if response_format == "json":
                    effective_system_prompt = (
                        "You must respond with a single valid JSON object, no markdown, no prose, no code fences.\n\n"
                        + system_prompt
                    )

                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                }
                payload: Dict[str, Any] = {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": effective_system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                }
                if response_format == "json" and not is_gemini:
                    payload["response_format"] = {"type": "json_object"}

                data = None
                for attempt in range(3):
                    try:
                        with httpx.Client(timeout=45.0) as client:
                            resp = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                            resp.raise_for_status()
                            data = resp.json()
                            break
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code in (429, 503) and attempt < 2:
                            time.sleep(1.5 * (attempt + 1))
                            continue
                        raise
                content = data["choices"][0]["message"]["content"]
                if response_format == "json":
                    try:
                        json.loads(content)
                    except json.JSONDecodeError:
                        stripped = _strip_json_fences(content)
                        try:
                            json.loads(stripped)
                            content = stripped
                        except json.JSONDecodeError as parse_err:
                            logger.warning("Failed to parse JSON response from LLM; returning raw content: %s", parse_err)
                usage = data.get("usage", {})
                latency = (time.time() - t0) * 1000
                return LLMResponse(
                    content=content,
                    input_tokens=usage.get("prompt_tokens", len(user_prompt.split())),
                    output_tokens=usage.get("completion_tokens", len(content.split())),
                    latency_ms=latency,
                    model=data.get("model") or self.model,
                )
            except Exception as exc:
                logger.warning("Live LLM generate() failed, falling back to offline simulator: %s", exc)

        # Offline deterministic fallback generator
        latency = (time.time() - t0) * 1000
        simulated_text = self._simulate_generation(system_prompt, user_prompt, response_format)
        in_tok = len(system_prompt.split()) + len(user_prompt.split())
        out_tok = len(simulated_text.split())
        return LLMResponse(content=simulated_text, input_tokens=in_tok, output_tokens=out_tok, latency_ms=latency, model="offline-simulator")

    def _simulate_generation(self, system_prompt: str, user_prompt: str, response_format: Optional[str]) -> str:
        """Simulate LLM response grounded strictly in context for testing and offline environments."""
        if response_format == "json" or "JSON" in system_prompt:
            sys_lower = system_prompt.lower()
            if "faithfulness" in sys_lower:
                return json.dumps({"faithfulness_score": 0.95, "reason": "Claims are fully supported by context."})

            if "relevancy" in sys_lower:
                return json.dumps({"relevancy_score": 0.92, "reason": "Directly answers the given question."})

            if "claim" in sys_lower:
                # Extract simple sentences as claims
                lines = [l.strip() for l in user_prompt.split("\n") if l.strip() and not l.startswith("Answer:")]
                claims = []
                for line in lines:
                    for s in re.split(r"[.!?]\s+", line):
                        if len(s.strip()) > 15:
                            claims.append(s.strip())
                return json.dumps(claims[:5] if claims else ["Knowledge base source statement identified."])
            
            if "entity" in sys_lower:
                # Extract basic capital words or subject-verb-object
                words = re.findall(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b", user_prompt)
                unique_words = list(dict.fromkeys(words))[:6]
                triples = []
                for i in range(0, len(unique_words) - 1, 2):
                    triples.append({
                        "source_entity": unique_words[i],
                        "relationship": "relates_to",
                        "target_entity": unique_words[i+1]
                    })
                return json.dumps(triples if triples else [{"source_entity": "Topic", "relationship": "contains", "target_entity": "Information"}])

            return json.dumps({"result": "Analysis complete."})

        # Answer generation
        # Find context lines
        context_matches = re.findall(r"Context:\s*(.*?)(?=\n\nQuestion:|\Z)", user_prompt, re.DOTALL)
        context = context_matches[0] if context_matches else user_prompt
        # Extract question
        q_match = re.search(r"Question:\s*(.*)", user_prompt)
        question = q_match.group(1).strip() if q_match else "the inquiry"

        sentences = [s.strip() for s in re.split(r"[.!?]\s+", context) if len(s.strip()) > 20]
        selected = sentences[:4] if sentences else ["The provided documents contain relevant background information."]

        answer = f"Based on the retrieved context, regarding {question}:\n\n"
        for i, s in enumerate(selected, 1):
            answer += f"- {s}.\n"
        answer += "\nSources referenced from the active knowledge base."
        return answer

    def get_embedding(self, text: str) -> List[float]:
        """Generate embedding vector using Gemini/OpenAI-compatible endpoint or local hash projection."""
        if self.is_live_configured():
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            payload: Dict[str, Any] = {"model": self.embedding_model, "input": text[:8000]}
            if "generativelanguage.googleapis.com" in self.base_url:
                payload["dimensions"] = self.dim
            try:
                for attempt in range(2):
                    try:
                        with httpx.Client(timeout=30.0) as client:
                            resp = client.post(
                                f"{self.base_url}/embeddings",
                                headers=headers,
                                json=payload,
                            )
                            resp.raise_for_status()
                        time.sleep(0.3)
                        data = resp.json()
                        return data["data"][0]["embedding"]
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code == 429 and attempt == 0:
                            time.sleep(2.0)
                            continue
                        raise
            except Exception as exc:
                logger.warning("Live get_embedding() failed, falling back to local projection: %s", exc)

        # Local deterministic normalized embedding vector
        vec = [0.0] * self.dim
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            return vec

        for tok in tokens:
            digest = hashlib.md5(tok.encode("utf-8")).digest()
            h = int.from_bytes(digest[:8], "little")
            idx = h % self.dim
            vec[idx] += 1.0

        # L2 normalize
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

llm_client = LLMClient()
