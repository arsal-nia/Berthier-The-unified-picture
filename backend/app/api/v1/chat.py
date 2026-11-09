from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import KnowledgeBaseModel
from app.conversations.service import ConversationService
from app.retrieval.vector.strategy import VectorRAGStrategy
from app.retrieval.graph.strategy import GraphRAGStrategy
from app.retrieval.grep.strategy import GrepRAGStrategy
from app.retrieval.hybrid.strategy import HybridRAGStrategy
from app.schemas.chat import (
    ChatQueryRequest,
    ChatQueryResponse,
    ConversationCreate,
    ConversationResponse,
    MessageResponse,
    CitationItem,
    EvidenceItem,
    BranchExecutionSummary,
    ClaimItem,
)

router = APIRouter(tags=["Chat & Retrieval"])

@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(data: ConversationCreate, db: Session = Depends(get_db)):
    svc = ConversationService(db)
    conv = svc.create(data.knowledge_base_id, data.title or "New Conversation")
    return ConversationResponse(
        id=conv.id,
        knowledge_base_id=conv.knowledge_base_id,
        title=conv.title,
        message_count=0,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )

@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(knowledge_base_id: str = None, db: Session = Depends(get_db)):
    svc = ConversationService(db)
    return svc.list(knowledge_base_id)

@router.get("/conversations/{conv_id}", response_model=List[MessageResponse])
def get_conversation_messages(conv_id: str, db: Session = Depends(get_db)):
    svc = ConversationService(db)
    conv = svc.get(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return svc.get_messages(conv_id)

@router.delete("/conversations/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conv_id: str, db: Session = Depends(get_db)):
    svc = ConversationService(db)
    success = svc.delete(conv_id)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return None

@router.post("/chat/query", response_model=ChatQueryResponse)
def query_rag(request: ChatQueryRequest, db: Session = Depends(get_db)):
    # Verify Knowledge Base exists
    kb = db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == request.knowledge_base_id).first()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")

    # Select strategy
    strat_name = request.strategy.lower()
    if strat_name == "vector":
        strategy = VectorRAGStrategy(db)
    elif strat_name == "graph":
        strategy = GraphRAGStrategy(db)
    elif strat_name == "grep":
        strategy = GrepRAGStrategy(db)
    elif strat_name == "hybrid":
        strategy = HybridRAGStrategy(db)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported strategy '{strat_name}'. Allowed: vector, graph, grep, hybrid")

    # Run retrieval and generation
    result = strategy.run(
        question=request.question,
        knowledge_base_id=request.knowledge_base_id,
        config=request.settings or {},
    )

    # Save to conversation history
    conv_svc = ConversationService(db)
    conv_id = request.conversation_id or "auto"
    msg = conv_svc.record_turn(
        conversation_id=conv_id,
        kb_id=request.knowledge_base_id,
        question=request.question,
        strategy_name=strat_name,
        result=result,
    )

    # Map responses
    citations = [CitationItem(**c) for c in result.citations]
    evidence = [EvidenceItem(**e) for e in result.retrieved_chunks]
    
    branch_summaries = None
    if "branch_summaries" in result.metadata:
        branch_summaries = [BranchExecutionSummary(**b) for b in result.metadata["branch_summaries"]]

    claims = None
    if "claims" in result.metadata:
        claims = [
            ClaimItem(
                claim_id=f"clm_{i}",
                canonical_text=c["canonical_text"],
                branches=c["branches"],
                supporting_chunk_ids=c["supporting_chunk_ids"],
                citations=c["citations"],
                disagreements=c.get("disagreements"),
            )
            for i, c in enumerate(result.metadata["claims"], 1)
        ]

    return ChatQueryResponse(
        answer_id=msg.answer_id,
        conversation_id=msg.conversation_id,
        knowledge_base_id=msg.knowledge_base_id,
        question=request.question,
        strategy=strat_name,
        answer=result.answer,
        citations=citations,
        retrieved_evidence=evidence,
        timings={
            "retrieval_ms": result.retrieval_latency_ms,
            "generation_ms": result.generation_latency_ms,
            "total_ms": result.total_latency_ms,
        },
        token_usage=result.token_usage,
        warnings=result.warnings,
        branch_summaries=branch_summaries,
        claims=claims,
        created_at=msg.created_at,
    )
