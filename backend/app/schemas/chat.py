from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict

class ChatQueryRequest(BaseModel):
    knowledge_base_id: str
    question: str = Field(..., min_length=1)
    strategy: str = Field(default="vector", pattern="^(vector|graph|grep|hybrid)$")
    conversation_id: Optional[str] = None
    settings: Optional[Dict[str, Any]] = Field(default_factory=dict)

class CitationItem(BaseModel):
    source_id: str
    source_name: str
    source_type: str
    chunk_id: Optional[str] = None
    page_number: Optional[int] = None
    timestamp: Optional[str] = None
    snippet: Optional[str] = None

class EvidenceItem(BaseModel):
    chunk_id: str
    source_id: str
    source_name: str
    source_type: str
    text: str
    score: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)
    provenance: Optional[Dict[str, Any]] = None

class ClaimItem(BaseModel):
    claim_id: str
    canonical_text: str
    branches: List[str]
    supporting_chunk_ids: List[str]
    citations: List[str]
    disagreements: Optional[str] = None

class BranchExecutionSummary(BaseModel):
    strategy: str
    status: str  # 'success', 'failed'
    latency_ms: float = 0.0
    evidence_count: int = 0
    answer_preview: Optional[str] = None
    error: Optional[str] = None

class ChatQueryResponse(BaseModel):
    answer_id: str
    conversation_id: str
    knowledge_base_id: str
    question: str
    strategy: str
    answer: str
    citations: List[CitationItem] = Field(default_factory=list)
    retrieved_evidence: List[EvidenceItem] = Field(default_factory=list)
    timings: Dict[str, float] = Field(default_factory=dict)  # retrieval_ms, generation_ms, total_ms
    token_usage: Optional[Dict[str, Any]] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    branch_summaries: Optional[List[BranchExecutionSummary]] = None
    claims: Optional[List[ClaimItem]] = None
    created_at: datetime

class ConversationCreate(BaseModel):
    knowledge_base_id: str
    title: Optional[str] = "New Conversation"

class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    title: str
    message_count: int = 0
    created_at: datetime
    updated_at: datetime

class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    knowledge_base_id: str
    role: str
    content: str
    strategy: Optional[str] = None
    answer_id: Optional[str] = None
    citations: Optional[List[CitationItem]] = None
    retrieved_evidence: Optional[List[EvidenceItem]] = None
    timings: Optional[Dict[str, float]] = None
    token_usage: Optional[Dict[str, Any]] = None
    warnings: Optional[List[str]] = None
    evaluation_id: Optional[str] = None
    created_at: datetime
