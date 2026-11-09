from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field

class EvaluationRequest(BaseModel):
    answer_id: str
    reference_answer: Optional[str] = None
    reference_contexts: Optional[List[str]] = None

class MetricResult(BaseModel):
    metric_name: str
    metric_value: Optional[float] = None
    metric_status: str  # 'evaluated', 'unavailable', 'failed'
    metric_details: Optional[str] = None
    category: str  # 'retrieval', 'answer', 'grounding', 'performance', 'cost'

class EvaluationResponse(BaseModel):
    evaluation_id: str
    answer_id: str
    query_id: Optional[str] = None
    knowledge_base_id: str
    strategy: str
    evaluation_model: str
    evaluation_version: str
    metrics: List[MetricResult]
    summary: Optional[Dict[str, Any]] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime
