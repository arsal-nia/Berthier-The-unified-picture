import json
from typing import Any, Optional, List
from sqlalchemy.orm import Session
from app.database.models import EvaluationModel, EvaluationMetricModel, MessageModel
from app.evaluation.metrics import metric_evaluator, MetricEvaluationResult
from app.generation.llm_client import llm_client
from app.schemas.evaluation import EvaluationResponse, MetricResult

def _parse_json(raw: Optional[str], default: Any) -> Any:
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default

class EvaluationEngine:
    def __init__(self, db: Session):
        self.db = db

    def evaluate_answer(
        self,
        answer_id: str,
        reference_answer: Optional[str] = None,
        reference_contexts: Optional[List[str]] = None,
    ) -> EvaluationResponse:
        # Fetch the message/answer record from DB
        msg = self.db.query(MessageModel).filter(MessageModel.answer_id == answer_id).first()
        if not msg:
            # Try searching by message ID
            msg = self.db.query(MessageModel).filter(MessageModel.id == answer_id).first()
            if not msg:
                raise ValueError(f"No answer found with answer_id: '{answer_id}'.")

        # Find preceding user question in this conversation
        user_msg = (
            self.db.query(MessageModel)
            .filter(MessageModel.conversation_id == msg.conversation_id, MessageModel.role == "user", MessageModel.created_at <= msg.created_at)
            .order_by(MessageModel.created_at.desc())
            .first()
        )
        question = user_msg.content if user_msg else "User inquiry"

        # Extract retrieved context, timings, and token usage from stored JSON
        evidence = _parse_json(msg.retrieved_evidence_json, [])
        context_chunks = [e.get("text", "") for e in evidence if e.get("text")]
        timings = _parse_json(msg.timings_json, {})
        token_usage = _parse_json(msg.token_usage_json, {})

        warnings = []
        metrics: List[MetricEvaluationResult] = []

        # Grounding: Faithfulness
        metrics.append(metric_evaluator.evaluate_faithfulness(question, msg.content, context_chunks))

        # Answer: Relevancy
        metrics.append(metric_evaluator.evaluate_answer_relevancy(question, msg.content))

        # Retrieval: Context Precision
        metrics.append(metric_evaluator.evaluate_context_precision(question, context_chunks))

        # Retrieval: Context Recall (unavailable if reference_contexts missing)
        recall_res = metric_evaluator.evaluate_context_recall(context_chunks, reference_contexts)
        metrics.append(recall_res)
        if recall_res.metric_status == "unavailable":
            warnings.append("Context recall unavailable: reference contexts not supplied.")

        # Answer: Correctness (unavailable if reference_answer missing)
        corr_res = metric_evaluator.evaluate_answer_correctness(msg.content, reference_answer)
        metrics.append(corr_res)
        if corr_res.metric_status == "unavailable":
            warnings.append("Answer correctness unavailable: reference answer not supplied.")

        # Performance Metrics
        retrieval_lat = timings.get("retrieval_ms", 0.0)
        generation_lat = timings.get("generation_ms", 0.0)
        total_lat = timings.get("total_ms", retrieval_lat + generation_lat)

        metrics.append(MetricEvaluationResult(
            metric_name="retrieval_latency",
            category="performance",
            metric_value=round(retrieval_lat, 2),
            metric_status="evaluated",
            metric_details=f"Retrieval took {retrieval_lat:.1f} ms.",
        ))

        metrics.append(MetricEvaluationResult(
            metric_name="generation_latency",
            category="performance",
            metric_value=round(generation_lat, 2),
            metric_status="evaluated",
            metric_details=f"Generation took {generation_lat:.1f} ms.",
        ))

        metrics.append(MetricEvaluationResult(
            metric_name="total_latency",
            category="performance",
            metric_value=round(total_lat, 2),
            metric_status="evaluated",
            metric_details=f"End-to-end latency was {total_lat:.1f} ms.",
        ))

        # Cost Metrics
        total_tok = token_usage.get("total_tokens", 0)
        cost_usd = token_usage.get("cost_usd", 0.0)

        metrics.append(MetricEvaluationResult(
            metric_name="token_usage",
            category="cost",
            metric_value=float(total_tok),
            metric_status="evaluated",
            metric_details=f"Consumed {total_tok} total tokens.",
        ))

        metrics.append(MetricEvaluationResult(
            metric_name="estimated_cost_usd",
            category="cost",
            metric_value=round(cost_usd, 6),
            metric_status="evaluated",
            metric_details=f"Estimated cost ${cost_usd:.6f} USD.",
        ))

        # Resolve the model actually used during LLM-based evaluation
        actual_eval_model = next((m.model_used for m in metrics if m.model_used), llm_client.model)

        # Persist Evaluation in Database
        eval_record = EvaluationModel(
            answer_id=answer_id,
            query_id=msg.id,
            knowledge_base_id=msg.knowledge_base_id,
            strategy=msg.strategy or "vector",
            evaluation_model=actual_eval_model,
            evaluation_version="1.0.0",
            warnings_json=json.dumps(warnings),
        )
        self.db.add(eval_record)
        self.db.commit()
        self.db.refresh(eval_record)

        for m in metrics:
            metric_row = EvaluationMetricModel(
                evaluation_id=eval_record.id,
                metric_name=m.metric_name,
                metric_value=m.metric_value,
                metric_status=m.metric_status,
                metric_details=m.metric_details,
                category=m.category,
            )
            self.db.add(metric_row)

        self.db.commit()

        return EvaluationResponse(
            evaluation_id=eval_record.id,
            answer_id=answer_id,
            query_id=msg.id,
            knowledge_base_id=msg.knowledge_base_id,
            strategy=msg.strategy or "vector",
            evaluation_model=eval_record.evaluation_model,
            evaluation_version=eval_record.evaluation_version,
            metrics=[
                MetricResult(
                    metric_name=m.metric_name,
                    metric_value=m.metric_value,
                    metric_status=m.metric_status,
                    metric_details=m.metric_details,
                    category=m.category,
                )
                for m in metrics
            ],
            warnings=warnings,
            created_at=eval_record.created_at,
        )

    def get_evaluation(self, evaluation_id: str) -> Optional[EvaluationResponse]:
        record = self.db.query(EvaluationModel).filter(EvaluationModel.id == evaluation_id).first()
        if not record:
            return None
        return self._format_response(record)

    def get_evaluation_for_answer(self, answer_id: str) -> Optional[EvaluationResponse]:
        record = (
            self.db.query(EvaluationModel)
            .filter(EvaluationModel.answer_id == answer_id)
            .order_by(EvaluationModel.created_at.desc())
            .first()
        )
        if not record:
            return None
        return self._format_response(record)

    def _format_response(self, record: EvaluationModel) -> EvaluationResponse:
        warnings = _parse_json(record.warnings_json, [])

        metrics = []
        for m in record.metrics:
            metrics.append(MetricResult(
                metric_name=m.metric_name,
                metric_value=m.metric_value,
                metric_status=m.metric_status,
                metric_details=m.metric_details,
                category=m.category,
            ))

        return EvaluationResponse(
            evaluation_id=record.id,
            answer_id=record.answer_id,
            query_id=record.query_id,
            knowledge_base_id=record.knowledge_base_id,
            strategy=record.strategy,
            evaluation_model=record.evaluation_model,
            evaluation_version=record.evaluation_version,
            metrics=metrics,
            warnings=warnings,
            created_at=record.created_at,
        )
