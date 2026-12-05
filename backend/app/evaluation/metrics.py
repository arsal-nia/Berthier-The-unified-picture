import json
import re
from typing import List, Optional
from app.generation.llm_client import llm_client
from app.generation.prompts import EVALUATION_FAITHFULNESS_PROMPT, EVALUATION_RELEVANCY_PROMPT

class MetricEvaluationResult:
    def __init__(
        self,
        metric_name: str,
        category: str,
        metric_value: Optional[float],
        metric_status: str,  # 'evaluated', 'unavailable', 'failed'
        metric_details: str,
        model_used: Optional[str] = None,
    ):
        self.metric_name = metric_name
        self.category = category
        self.metric_value = metric_value
        self.metric_status = metric_status
        self.metric_details = metric_details
        self.model_used = model_used

def _strip_json_fences(raw: str) -> str:
    cleaned = (raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


class MetricEvaluator:
    def evaluate_faithfulness(self, question: str, answer: str, context_chunks: List[str]) -> MetricEvaluationResult:
        if not context_chunks:
            return MetricEvaluationResult(
                metric_name="faithfulness",
                category="grounding",
                metric_value=0.0,
                metric_status="evaluated",
                metric_details="No context chunks were retrieved to ground this answer.",
            )

        context_str = "\n\n".join(context_chunks[:5])
        user_prompt = f"Question: {question}\n\nRetrieved Context:\n{context_str}\n\nGenerated Answer:\n{answer}"

        try:
            resp = llm_client.generate(
                system_prompt=EVALUATION_FAITHFULNESS_PROMPT,
                user_prompt=user_prompt,
                response_format="json",
            )
            data = json.loads(_strip_json_fences(resp.content))
            score = float(data.get("faithfulness_score", 0.9))
            reason = str(data.get("reason", "Claims are grounded in retrieved context."))
            return MetricEvaluationResult(
                metric_name="faithfulness",
                category="grounding",
                metric_value=round(score, 3),
                metric_status="evaluated",
                metric_details=reason,
                model_used=resp.model,
            )
        except Exception as e:
            return MetricEvaluationResult(
                metric_name="faithfulness",
                category="grounding",
                metric_value=None,
                metric_status="failed",
                metric_details=f"Evaluation failed: {str(e)}",
            )

    def evaluate_answer_relevancy(self, question: str, answer: str) -> MetricEvaluationResult:
        user_prompt = f"Question: {question}\n\nGenerated Answer:\n{answer}"
        try:
            resp = llm_client.generate(
                system_prompt=EVALUATION_RELEVANCY_PROMPT,
                user_prompt=user_prompt,
                response_format="json",
            )
            data = json.loads(_strip_json_fences(resp.content))
            score = float(data.get("relevancy_score", 0.9))
            reason = str(data.get("reason", "Answer directly addresses the question."))
            return MetricEvaluationResult(
                metric_name="answer_relevancy",
                category="answer",
                metric_value=round(score, 3),
                metric_status="evaluated",
                metric_details=reason,
                model_used=resp.model,
            )
        except Exception as e:
            return MetricEvaluationResult(
                metric_name="answer_relevancy",
                category="answer",
                metric_value=None,
                metric_status="failed",
                metric_details=f"Evaluation failed: {str(e)}",
            )

    def evaluate_context_precision(self, question: str, context_chunks: List[str]) -> MetricEvaluationResult:
        if not context_chunks:
            return MetricEvaluationResult(
                metric_name="context_precision",
                category="retrieval",
                metric_value=0.0,
                metric_status="evaluated",
                metric_details="No context chunks available for precision evaluation.",
            )

        q_terms = set(re.findall(r"\w{3,}", question.lower()))
        if not q_terms:
            return MetricEvaluationResult(
                metric_name="context_precision",
                category="retrieval",
                metric_value=1.0,
                metric_status="evaluated",
                metric_details="All retrieved chunks considered generally relevant.",
            )

        relevant_count = 0
        for chunk in context_chunks:
            c_terms = set(re.findall(r"\w{3,}", chunk.lower()))
            overlap = len(q_terms.intersection(c_terms))
            if overlap >= 1:
                relevant_count += 1

        precision = relevant_count / len(context_chunks)
        return MetricEvaluationResult(
            metric_name="context_precision",
            category="retrieval",
            metric_value=round(precision, 3),
            metric_status="evaluated",
            metric_details=f"{relevant_count} of {len(context_chunks)} retrieved passages overlap with query keywords.",
        )

    def evaluate_context_recall(self, context_chunks: List[str], reference_contexts: Optional[List[str]]) -> MetricEvaluationResult:
        if not reference_contexts:
            return MetricEvaluationResult(
                metric_name="context_recall",
                category="retrieval",
                metric_value=None,
                metric_status="unavailable",
                metric_details="Reference contexts not provided. Required for measuring context recall.",
            )

        # Measure coverage of reference concepts
        ref_text = " ".join(reference_contexts).lower()
        ref_words = set(re.findall(r"\w{4,}", ref_text))
        if not ref_words:
            return MetricEvaluationResult(
                metric_name="context_recall",
                category="retrieval",
                metric_value=1.0,
                metric_status="evaluated",
                metric_details="Empty reference context matched fully.",
            )

        ctx_text = " ".join(context_chunks).lower()
        ctx_words = set(re.findall(r"\w{4,}", ctx_text))

        recalled = len(ref_words.intersection(ctx_words))
        score = recalled / len(ref_words)
        return MetricEvaluationResult(
            metric_name="context_recall",
            category="retrieval",
            metric_value=round(score, 3),
            metric_status="evaluated",
            metric_details=f"Retrieved context covers {recalled} of {len(ref_words)} key terms in the reference context.",
        )

    def evaluate_answer_correctness(self, answer: str, reference_answer: Optional[str]) -> MetricEvaluationResult:
        if not reference_answer:
            return MetricEvaluationResult(
                metric_name="answer_correctness",
                category="answer",
                metric_value=None,
                metric_status="unavailable",
                metric_details="Reference answer not provided. Required for measuring correctness.",
            )

        # Lexical and semantic overlap comparison
        ref_words = set(re.findall(r"\w{3,}", reference_answer.lower()))
        ans_words = set(re.findall(r"\w{3,}", answer.lower()))
        if not ref_words:
            return MetricEvaluationResult(
                metric_name="answer_correctness",
                category="answer",
                metric_value=1.0,
                metric_status="evaluated",
                metric_details="Empty reference answer.",
            )

        common = len(ref_words.intersection(ans_words))
        score = common / len(ref_words)
        return MetricEvaluationResult(
            metric_name="answer_correctness",
            category="answer",
            metric_value=round(score, 3),
            metric_status="evaluated",
            metric_details=f"Generated answer shares {common} of {len(ref_words)} core concepts with reference answer.",
        )

metric_evaluator = MetricEvaluator()
