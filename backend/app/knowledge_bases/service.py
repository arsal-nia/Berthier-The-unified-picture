from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.models import KnowledgeBaseModel, SourceModel, ChunkModel
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseUpdate, KnowledgeBaseResponse

class KnowledgeBaseService:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: KnowledgeBaseCreate) -> KnowledgeBaseModel:
        kb = KnowledgeBaseModel(
            name=data.name,
            description=data.description or "",
            settings=data.settings or {},
        )
        self.db.add(kb)
        self.db.commit()
        self.db.refresh(kb)
        return kb

    def list(self) -> List[KnowledgeBaseResponse]:
        kbs = self.db.query(KnowledgeBaseModel).order_by(KnowledgeBaseModel.created_at.desc()).all()
        results = []
        for kb in kbs:
            source_count = self.db.query(func.count(SourceModel.id)).filter(SourceModel.knowledge_base_id == kb.id).scalar() or 0
            chunk_count = self.db.query(func.count(ChunkModel.id)).filter(ChunkModel.knowledge_base_id == kb.id).scalar() or 0
            results.append(KnowledgeBaseResponse(
                id=kb.id,
                name=kb.name,
                description=kb.description,
                status=kb.status,
                settings=kb.settings,
                source_count=source_count,
                chunk_count=chunk_count,
                created_at=kb.created_at,
                updated_at=kb.updated_at,
            ))
        return results

    def get(self, kb_id: str) -> Optional[KnowledgeBaseResponse]:
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            return None
        source_count = self.db.query(func.count(SourceModel.id)).filter(SourceModel.knowledge_base_id == kb.id).scalar() or 0
        chunk_count = self.db.query(func.count(ChunkModel.id)).filter(ChunkModel.knowledge_base_id == kb.id).scalar() or 0
        return KnowledgeBaseResponse(
            id=kb.id,
            name=kb.name,
            description=kb.description,
            status=kb.status,
            settings=kb.settings,
            source_count=source_count,
            chunk_count=chunk_count,
            created_at=kb.created_at,
            updated_at=kb.updated_at,
        )

    def update(self, kb_id: str, data: KnowledgeBaseUpdate) -> Optional[KnowledgeBaseModel]:
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            return None
        if data.name is not None:
            kb.name = data.name
        if data.description is not None:
            kb.description = data.description
        if data.settings is not None:
            kb.settings = data.settings
        self.db.commit()
        self.db.refresh(kb)
        return kb

    def delete(self, kb_id: str) -> bool:
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            return False
        
        # Cascade delete cleans up DB models
        self.db.delete(kb)
        self.db.commit()

        # Clean up indexes & file storage
        try:
            from app.indexing.vector_index import vector_index_service
            from app.indexing.graph_index import graph_index_service
            from app.indexing.lexical_index import lexical_index_service
            vector_index_service.delete_knowledge_base(kb_id)
            graph_index_service.delete_knowledge_base(kb_id)
            lexical_index_service.delete_knowledge_base(kb_id)
        except Exception:
            pass

        return True
