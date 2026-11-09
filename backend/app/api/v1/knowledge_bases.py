from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.knowledge_bases.service import KnowledgeBaseService
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseUpdate, KnowledgeBaseResponse

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge Bases"])

@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
def create_knowledge_base(data: KnowledgeBaseCreate, db: Session = Depends(get_db)):
    svc = KnowledgeBaseService(db)
    kb = svc.create(data)
    res = svc.get(kb.id)
    return res

@router.get("", response_model=List[KnowledgeBaseResponse])
def list_knowledge_bases(db: Session = Depends(get_db)):
    svc = KnowledgeBaseService(db)
    return svc.list()

@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
def get_knowledge_base(kb_id: str, db: Session = Depends(get_db)):
    svc = KnowledgeBaseService(db)
    kb = svc.get(kb_id)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    return kb

@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse)
def update_knowledge_base(kb_id: str, data: KnowledgeBaseUpdate, db: Session = Depends(get_db)):
    svc = KnowledgeBaseService(db)
    kb = svc.update(kb_id, data)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    return svc.get(kb_id)

@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_knowledge_base(kb_id: str, db: Session = Depends(get_db)):
    svc = KnowledgeBaseService(db)
    success = svc.delete(kb_id)
    if not success:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    return None
