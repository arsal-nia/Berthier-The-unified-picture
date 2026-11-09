import os
from pathlib import Path
from typing import Optional

def load_dotenv_file(filepath: Path):
    """Simple parser to load .env file into os.environ if present."""
    if not filepath.is_file():
        return
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass

# Determine root dir (3 levels up from this file: backend/app/core -> project_root)
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
load_dotenv_file(BASE_DIR / ".env")

class Settings:
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "Multi-Strategy RAG Platform")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "true").lower() in ("true", "1", "yes")
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))
    API_V1_PREFIX: str = os.getenv("API_V1_PREFIX", "/api/v1")

    # Storage paths
    STORAGE_DIR: Path = BASE_DIR / os.getenv("STORAGE_DIR", "./storage")
    ORIGINALS_DIR: Path = STORAGE_DIR / "originals"
    EXTRACTED_DIR: Path = STORAGE_DIR / "extracted"
    TEMP_DIR: Path = STORAGE_DIR / "temporary"
    VECTOR_STORE_DIR: Path = STORAGE_DIR / "vector_store"
    GRAPH_STORE_DIR: Path = STORAGE_DIR / "graph_store"

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{STORAGE_DIR / 'rag_platform.db'}")

    # Vector store
    QDRANT_PATH: Optional[str] = os.getenv("QDRANT_PATH", str(VECTOR_STORE_DIR))
    QDRANT_URL: Optional[str] = os.getenv("QDRANT_URL", None)
    QDRANT_API_KEY: Optional[str] = os.getenv("QDRANT_API_KEY", None)

    # Graph store (Neo4j)
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password")

    # Lexical search
    RIPGREP_PATH: str = os.getenv("RIPGREP_PATH", "rg")

    # LLM & Embeddings
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY") or None
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    EMBEDDING_DIMENSION: int = int(os.getenv("EMBEDDING_DIMENSION", "1536"))

    # Evaluation
    EVALUATION_MODEL: str = os.getenv("EVALUATION_MODEL", "gpt-4o-mini")
    EVALUATION_ENABLED: bool = os.getenv("EVALUATION_ENABLED", "true").lower() in ("true", "1", "yes")

    # Hybrid RAG
    HYBRID_FUSION_MODE: str = os.getenv("HYBRID_FUSION_MODE", "partial") # 'partial' or 'strict'
    DEFAULT_TOP_K: int = int(os.getenv("DEFAULT_TOP_K", "5"))

    def ensure_directories(self):
        """Ensure all storage directories exist."""
        for path in [
            self.STORAGE_DIR,
            self.ORIGINALS_DIR,
            self.EXTRACTED_DIR,
            self.TEMP_DIR,
            self.VECTOR_STORE_DIR,
            self.GRAPH_STORE_DIR,
        ]:
            path.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.ensure_directories()
