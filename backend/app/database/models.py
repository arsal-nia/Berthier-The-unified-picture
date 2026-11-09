from datetime import datetime
import json
import uuid
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Float,
    DateTime,
    ForeignKey,
    Boolean,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

def generate_id(prefix: str = "") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}" if prefix else uuid.uuid4().hex

class KnowledgeBaseModel(Base):
    __tablename__ = "knowledge_bases"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("kb"))
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    status = Column(String(50), default="ready")
    settings_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    sources = relationship("SourceModel", back_populates="knowledge_base", cascade="all, delete-orphan")
    chunks = relationship("ChunkModel", back_populates="knowledge_base", cascade="all, delete-orphan")
    conversations = relationship("ConversationModel", back_populates="knowledge_base", cascade="all, delete-orphan")

    @property
    def settings(self) -> Dict[str, Any]:
        try:
            return json.loads(self.settings_json or "{}")
        except Exception:
            return {}

    @settings.setter
    def settings(self, value: Dict[str, Any]):
        self.settings_json = json.dumps(value or {})


class SourceModel(Base):
    __tablename__ = "sources"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("src"))
    knowledge_base_id = Column(String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    source_type = Column(String(50), nullable=False)  # 'document', 'website', 'youtube'
    source_name = Column(String(255), nullable=False)
    source_uri = Column(Text, nullable=False)
    status = Column(String(50), default="pending")  # 'pending', 'extracting', 'processing', 'indexing', 'completed', 'failed'
    content_hash = Column(String(64), nullable=True)
    error_message = Column(Text, nullable=True)
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    knowledge_base = relationship("KnowledgeBaseModel", back_populates="sources")
    chunks = relationship("ChunkModel", back_populates="source", cascade="all, delete-orphan")

    @property
    def metadata_dict(self) -> Dict[str, Any]:
        try:
            return json.loads(self.metadata_json or "{}")
        except Exception:
            return {}

    @metadata_dict.setter
    def metadata_dict(self, val: Dict[str, Any]):
        self.metadata_json = json.dumps(val or {})


class ChunkModel(Base):
    __tablename__ = "chunks"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("chk"))
    source_id = Column(String(64), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    knowledge_base_id = Column(String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    text = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False, default=0)
    page_number = Column(Integer, nullable=True)
    heading_path = Column(String(500), nullable=True)
    start_timestamp = Column(String(50), nullable=True)
    end_timestamp = Column(String(50), nullable=True)
    content_hash = Column(String(64), nullable=False)
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)

    source = relationship("SourceModel", back_populates="chunks")
    knowledge_base = relationship("KnowledgeBaseModel", back_populates="chunks")

    @property
    def metadata_dict(self) -> Dict[str, Any]:
        try:
            return json.loads(self.metadata_json or "{}")
        except Exception:
            return {}

    @metadata_dict.setter
    def metadata_dict(self, val: Dict[str, Any]):
        self.metadata_json = json.dumps(val or {})


class IngestionJobModel(Base):
    __tablename__ = "ingestion_jobs"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("job"))
    knowledge_base_id = Column(String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="pending")  # 'pending', 'extracting', 'processing', 'indexing', 'completed', 'failed', 'partially_failed'
    total_sources = Column(Integer, default=0)
    processed_sources = Column(Integer, default=0)
    failed_sources = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    details_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ConversationModel(Base):
    __tablename__ = "conversations"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("conv"))
    knowledge_base_id = Column(String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), default="New Conversation")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    knowledge_base = relationship("KnowledgeBaseModel", back_populates="conversations")
    messages = relationship("MessageModel", back_populates="conversation", cascade="all, delete-orphan", order_by="MessageModel.created_at")


class MessageModel(Base):
    __tablename__ = "messages"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("msg"))
    conversation_id = Column(String(64), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    knowledge_base_id = Column(String(64), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(50), nullable=False)  # 'user', 'assistant'
    content = Column(Text, nullable=False)
    strategy = Column(String(50), nullable=True)  # 'vector', 'graph', 'grep', 'hybrid'
    answer_id = Column(String(64), nullable=True, index=True)
    citations_json = Column(Text, default="[]")
    retrieved_evidence_json = Column(Text, default="[]")
    timings_json = Column(Text, default="{}")
    token_usage_json = Column(Text, default="{}")
    warnings_json = Column(Text, default="[]")
    branch_summaries_json = Column(Text, default="[]")
    claims_json = Column(Text, default="[]")
    status = Column(String(50), default="completed")
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("ConversationModel", back_populates="messages")


class EvaluationModel(Base):
    __tablename__ = "evaluations"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("eval"))
    answer_id = Column(String(64), nullable=False, index=True)
    query_id = Column(String(64), nullable=True)
    knowledge_base_id = Column(String(64), nullable=False)
    strategy = Column(String(50), nullable=False)
    evaluation_model = Column(String(100), default="gpt-4o-mini")
    evaluation_version = Column(String(50), default="1.0.0")
    summary_json = Column(Text, default="{}")
    warnings_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)

    metrics = relationship("EvaluationMetricModel", back_populates="evaluation", cascade="all, delete-orphan")


class EvaluationMetricModel(Base):
    __tablename__ = "evaluation_metrics"

    id = Column(String(64), primary_key=True, default=lambda: generate_id("em"))
    evaluation_id = Column(String(64), ForeignKey("evaluations.id", ondelete="CASCADE"), nullable=False)
    metric_name = Column(String(100), nullable=False)
    metric_value = Column(Float, nullable=True)
    metric_status = Column(String(50), nullable=False)  # 'evaluated', 'unavailable', 'failed'
    metric_details = Column(Text, nullable=True)
    category = Column(String(50), nullable=False)  # 'retrieval', 'answer', 'grounding', 'performance', 'cost'
    created_at = Column(DateTime, default=datetime.utcnow)

    evaluation = relationship("EvaluationModel", back_populates="metrics")
