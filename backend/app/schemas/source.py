from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

class SourceUrlCreate(BaseModel):
    url: str

class SourceYoutubeCreate(BaseModel):
    url: str

class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    source_type: str
    source_name: str
    source_uri: str
    status: str
    content_hash: Optional[str] = None
    chunk_count: int = 0
    error_message: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
