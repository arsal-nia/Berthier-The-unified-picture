"""FastAPI application entry point for the Multi-Strategy RAG Platform."""

from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from app.core.config import settings
from app.database.session import init_db
from app.api.v1.router import api_router
from app.api.v1.auth import get_valid_session, SESSION_COOKIE_NAME
from app.generation.llm_client import llm_client

logger = logging.getLogger(__name__)


def _prune_incompatible_vector_files():
    """Remove persisted vector files whose dimension does not match EMBEDDING_DIMENSION."""
    for vec_dir in (settings.VECTOR_STORE_DIR, settings.STORAGE_DIR / "vectors"):
        if not vec_dir.is_dir():
            continue
        for fpath in vec_dir.glob("vectors_*.json"):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list) and data and isinstance(data[0], dict):
                    vec = data[0].get("vector")
                    if isinstance(vec, list) and len(vec) != settings.EMBEDDING_DIMENSION:
                        logger.warning(
                            "Skipping incompatible vector file %s (stored dim=%d, expected=%d); treating as empty.",
                            fpath,
                            len(vec),
                            settings.EMBEDDING_DIMENSION,
                        )
                        fpath.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("Could not inspect vector file %s: %s", fpath, exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure directories and initialize database
    settings.ensure_directories()
    init_db()
    _prune_incompatible_vector_files()

    provider = (
        "Gemini (Google AI Studio)"
        if "generativelanguage.googleapis.com" in llm_client.base_url
        else f"OpenAI-compatible ({llm_client.base_url})"
    )
    logger.info(
        "LLM Startup | provider=%s | llm_model=%s | embedding_model=%s | embedding_dim=%d | live_mode=%s",
        provider,
        llm_client.model,
        llm_client.embedding_model,
        llm_client.dim,
        llm_client.is_live_configured(),
    )
    yield

# Initialize FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    description="Multi-Strategy RAG Platform supporting Vector RAG, Graph RAG, GrepRAG, and Answer-Level Hybrid RAG.",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS Configuration for local development & frontend clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include versioned API v1 routes
app.include_router(api_router, prefix=settings.API_V1_PREFIX)

@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "database": settings.DATABASE_URL.split("://")[0],
        "hybrid_mode": settings.HYBRID_FUSION_MODE,
    }

# Mount frontend static assets if present
frontend_dir = Path(__file__).resolve().parent.parent / "frontend-prototype" / "src"
PUBLIC_HTML_PAGES = {"index", "about", "login"}

if frontend_dir.exists():
    for subdir in ("css", "js", "assets"):
        subpath = frontend_dir / subdir
        if subpath.exists():
            app.mount(f"/{subdir}", StaticFiles(directory=str(subpath)), name=f"frontend_{subdir}")

    @app.get("/", tags=["Frontend UI"], include_in_schema=False)
    def serve_frontend_root():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"message": f"{settings.PROJECT_NAME} API running. Visit /docs for Swagger."}

    @app.get("/{page_name}.html", tags=["Frontend UI"], include_in_schema=False)
    def serve_frontend_page(page_name: str, request: Request):
        session = get_valid_session(request.cookies.get(SESSION_COOKIE_NAME))

        if page_name == "login" and session:
            return RedirectResponse(url="/knowledge-base.html", status_code=302)

        if page_name not in PUBLIC_HTML_PAGES and not session:
            return RedirectResponse(url=f"/login.html?next={page_name}.html", status_code=302)

        page_file = frontend_dir / f"{page_name}.html"
        if page_file.is_file():
            resp = FileResponse(str(page_file))
            if page_name not in PUBLIC_HTML_PAGES:
                resp.headers["Cache-Control"] = "no-store"
            return resp
        return FileResponse(str(frontend_dir / "index.html"))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
