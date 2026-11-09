import json
from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.models import ConversationModel, MessageModel, EvaluationModel, KnowledgeBaseModel, generate_id
from app.schemas.chat import (
    ConversationResponse,
    MessageResponse,
    CitationItem,
    EvidenceItem,
)
from app.retrieval.interfaces.strategy import RetrievalResult

class ConversationService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, kb_id: str, title: str = "New Conversation") -> ConversationModel:
        conv = ConversationModel(
            knowledge_base_id=kb_id,
            title=title or "New Conversation",
        )
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def list(self, kb_id: Optional[str] = None) -> List[ConversationResponse]:
        query = self.db.query(ConversationModel)
        if kb_id:
            query = query.filter(ConversationModel.knowledge_base_id == kb_id)
        convs = query.order_by(ConversationModel.updated_at.desc()).all()

        results = []
        for c in convs:
            msg_count = self.db.query(func.count(MessageModel.id)).filter(MessageModel.conversation_id == c.id).scalar() or 0
            results.append(ConversationResponse(
                id=c.id,
                knowledge_base_id=c.knowledge_base_id,
                title=c.title,
                message_count=msg_count,
                created_at=c.created_at,
                updated_at=c.updated_at,
            ))
        return results

    def get(self, conv_id: str) -> Optional[ConversationModel]:
        return self.db.query(ConversationModel).filter(ConversationModel.id == conv_id).first()

    def get_messages(self, conv_id: str) -> List[MessageResponse]:
        msgs = (
            self.db.query(MessageModel)
            .filter(MessageModel.conversation_id == conv_id)
            .order_by(MessageModel.created_at.asc())
            .all()
        )
        responses = []
        for m in msgs:
            citations = []
            try:
                for c in json.loads(m.citations_json or "[]"):
                    citations.append(CitationItem(**c))
            except Exception:
                pass

            evidence = []
            try:
                for e in json.loads(m.retrieved_evidence_json or "[]"):
                    evidence.append(EvidenceItem(**e))
            except Exception:
                pass

            timings = {}
            try:
                timings = json.loads(m.timings_json or "{}")
            except Exception:
                pass

            token_usage = {}
            try:
                token_usage = json.loads(m.token_usage_json or "{}")
            except Exception:
                pass

            warnings = []
            try:
                warnings = json.loads(m.warnings_json or "[]")
            except Exception:
                pass

            # Check if an evaluation exists
            eval_record = self.db.query(EvaluationModel).filter(EvaluationModel.answer_id == m.answer_id).first() if m.answer_id else None

            responses.append(MessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                knowledge_base_id=m.knowledge_base_id,
                role=m.role,
                content=m.content,
                strategy=m.strategy,
                answer_id=m.answer_id,
                citations=citations,
                retrieved_evidence=evidence,
                timings=timings,
                token_usage=token_usage,
                warnings=warnings,
                evaluation_id=eval_record.id if eval_record else None,
                created_at=m.created_at,
            ))
        return responses

    def delete(self, conv_id: str) -> bool:
        conv = self.db.query(ConversationModel).filter(ConversationModel.id == conv_id).first()
        if not conv:
            return False
        self.db.delete(conv)
        self.db.commit()
        return True

    def record_turn(
        self,
        conversation_id: str,
        kb_id: str,
        question: str,
        strategy_name: str,
        result: RetrievalResult,
    ) -> MessageModel:
        conv = self.get(conversation_id)
        if not conv:
            conv = self.create(kb_id, title=question[:50])
            conversation_id = conv.id
        else:
            # Update title if it's the default
            if conv.title == "New Conversation":
                conv.title = question[:50]
                self.db.commit()

        # User question message
        user_msg = MessageModel(
            conversation_id=conversation_id,
            knowledge_base_id=kb_id,
            role="user",
            content=question,
        )
        self.db.add(user_msg)

        # Assistant response message
        answer_id = generate_id("ans")
        branch_summaries = result.metadata.get("branch_summaries", [])
        claims = result.metadata.get("claims", [])

        assistant_msg = MessageModel(
            conversation_id=conversation_id,
            knowledge_base_id=kb_id,
            role="assistant",
            content=result.answer,
            strategy=strategy_name,
            answer_id=answer_id,
            citations_json=json.dumps(result.citations),
            retrieved_evidence_json=json.dumps(result.retrieved_chunks),
            timings_json=json.dumps({
                "retrieval_ms": result.retrieval_latency_ms,
                "generation_ms": result.generation_latency_ms,
                "total_ms": result.total_latency_ms,
            }),
            token_usage_json=json.dumps(result.token_usage),
            warnings_json=json.dumps(result.warnings),
            branch_summaries_json=json.dumps(branch_summaries),
            claims_json=json.dumps(claims),
        )
        self.db.add(assistant_msg)

        conv.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(assistant_msg)
        return assistant_msg
