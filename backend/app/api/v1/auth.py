"""Authentication and server-side session management (Lecture 12)."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Dict, Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.models import UserModel
from app.database.session import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Server-side session store: { session_id: { "user_id": ..., "username": ..., "expires_at": ... } }
SESSION_STORE: Dict[str, dict] = {}
SESSION_COOKIE_NAME = "sessionId"
SESSION_MAX_AGE = 30 * 60  # 30 minutes (in seconds)


class AuthCredentials(BaseModel):
    username: Optional[str] = None
    password: Optional[str] = None


def _hash_password(password: str) -> str:
    """Hash a password with a random salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored salted PBKDF2 hash."""
    try:
        salt, expected_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(digest, expected_digest)


def get_valid_session(session_id: Optional[str]) -> Optional[dict]:
    """Look up a session ID on the server and expire it if past maxAge."""
    if not session_id:
        return None
    session_data = SESSION_STORE.get(session_id)
    if not session_data:
        return None
    if datetime.now(timezone.utc) > session_data["expires_at"]:
        SESSION_STORE.pop(session_id, None)
        return None
    return session_data


def require_login(sessionId: Optional[str] = Cookie(default=None)) -> dict:
    """FastAPI dependency that protects routes requiring an active login session."""
    session_data = get_valid_session(sessionId)
    if not session_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please log in first.",
        )
    return session_data


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: AuthCredentials, response: Response, db: Session = Depends(get_db)):
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username and password are required.",
        )
    if len(username) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be at least 3 characters.",
        )
    if len(password) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 4 characters.",
        )

    existing = db.query(UserModel).filter(func.lower(UserModel.username) == username.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken.",
        )

    user = UserModel(
        username=username,
        password_hash=_hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    response.headers["Cache-Control"] = "no-store"
    return {
        "id": user.id,
        "username": user.username,
        "message": "Account created successfully.",
    }


@router.post("/login", status_code=status.HTTP_200_OK)
def login(payload: AuthCredentials, response: Response, db: Session = Depends(get_db)):
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username and password are required.",
        )

    user = db.query(UserModel).filter(func.lower(UserModel.username) == username.lower()).first()
    if not user or not _verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    session_id = secrets.token_urlsafe(32)
    SESSION_STORE[session_id] = {
        "user_id": user.id,
        "username": user.username,
        "expires_at": datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE),
    }

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        secure=(settings.ENVIRONMENT == "production"),
        samesite="lax",
        max_age=SESSION_MAX_AGE,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"

    return {
        "user_id": user.id,
        "username": user.username,
        "message": "Logged in!",
    }


@router.get("/me", status_code=status.HTTP_200_OK)
def get_me(response: Response, current_user: dict = Depends(require_login)):
    response.headers["Cache-Control"] = "no-store"
    return {
        "user_id": current_user["user_id"],
        "username": current_user["username"],
    }


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(response: Response, sessionId: Optional[str] = Cookie(default=None)):
    if sessionId:
        SESSION_STORE.pop(sessionId, None)

    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"message": "Logged out."}
