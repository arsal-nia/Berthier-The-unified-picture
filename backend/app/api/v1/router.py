from fastapi import APIRouter
from app.api.v1.knowledge_bases import router as kb_router
from app.api.v1.sources import router as source_router
from app.api.v1.chat import router as chat_router
from app.api.v1.evaluations import router as eval_router
from app.api.v1.jobs import router as job_router
from app.api.v1.feedback import router as feedback_router

api_router = APIRouter()
api_router.include_router(kb_router)
api_router.include_router(source_router)
api_router.include_router(chat_router)
api_router.include_router(eval_router)
api_router.include_router(job_router)
api_router.include_router(feedback_router)
