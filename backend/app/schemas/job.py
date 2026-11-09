from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict

class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    knowledge_base_id: str
    status: str  # 'pending', 'extracting', 'processing', 'indexing', 'completed', 'failed', 'partially_failed'
    total_sources: int
    processed_sources: int
    failed_sources: int
    error_message: Optional[str] = None
    details: Optional[Dict[str, Any]] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
