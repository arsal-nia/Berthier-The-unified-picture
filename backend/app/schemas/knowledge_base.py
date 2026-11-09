from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default="", max_length=500)
    settings: Optional[Dict[str, Any]] = Field(default_factory=dict)

class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    settings: Optional[Dict[str, Any]] = None

class KnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str] = ""
    status: str = "ready"
    settings: Optional[Dict[str, Any]] = Field(default_factory=dict)
    source_count: int = 0
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime
