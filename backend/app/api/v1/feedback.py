import json
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4
from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from app.core.config import settings

router = APIRouter(prefix="/feedback", tags=["Feedback"])


class FeedbackCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: Optional[str] = Field(default=None, max_length=160)
    category: str = Field(default="general", max_length=60)
    rating: int = Field(default=5, ge=1, le=5)
    message: str = Field(..., min_length=1, max_length=4000)


class FeedbackResponse(BaseModel):
    id: str
    name: str
    email: Optional[str] = None
    category: str
    rating: int
    message: str
    created_at: str


def _feedback_file():
    settings.ensure_directories()
    return settings.STORAGE_DIR / "feedback.json"


def _load_feedback() -> List[dict]:
    path = _feedback_file()
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_feedback(items: List[dict]) -> None:
    path = _feedback_file()
    path.write_text(json.dumps(items, indent=2), encoding="utf-8")


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(payload: FeedbackCreate):
    """Store user feedback submitted from the frontend feedback form."""
    items = _load_feedback()
    entry = {
        "id": f"fb_{uuid4().hex[:12]}",
        "name": payload.name.strip(),
        "email": payload.email.strip() if payload.email else None,
        "category": payload.category.strip(),
        "rating": payload.rating,
        "message": payload.message.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    items.insert(0, entry)
    _save_feedback(items)
    return FeedbackResponse(**entry)


@router.get("", response_model=List[FeedbackResponse])
def list_feedback():
    """Return submitted feedback entries, newest first."""
    return [FeedbackResponse(**item) for item in _load_feedback()]
