# Multi-Strategy RAG Platform

A modular, multi-source Retrieval-Augmented Generation (RAG) platform supporting **Vector RAG**, **Graph RAG**, **GrepRAG**, and **Answer-Level Hybrid RAG**.

## Architecture Overview

```
                 PROTOTYPE FRONTEND (SPA)
                         |
                    HTTP / JSON
                         |
                    FASTAPI API (/api/v1)
                         |
              APPLICATION SERVICES
                         |
       +-----------------+------------------+
       |                 |                  |
 Knowledge Base      Chat Service       Evaluation
    Service               |               Service
       |                  |                  |
 Ingestion Pipeline   RAG Router       Evaluation Engine
       |                  |                  |
 Processing         +----+----+             |
       |             |    |    |             |
 Shared Content      V    G    P             |
       |             |    |    |             |
 Indexing            +----+----+             |
       |                  |                  |
 +-----+------+-----------+                  |
 |            |                              |
Vector       Graph       Lexical             |
Index        Store       Index               |
 |            |             |                |
 +------------+-------------+----------------+
                         |
             PostgreSQL / SQLite Storage
```

### The Four RAG Strategies

1. **Vector RAG**: Semantic retrieval using dense embeddings and vector similarity.
2. **Graph RAG**: Entity and relationship extraction with bounded graph traversal and source provenance.
3. **GrepRAG**: Lexical matching over normalized extracted text passages with safe pattern extraction.
4. **Hybrid RAG (Answer-Level Fusion)**: Runs Vector, Graph, and Grep branches independently, extracts factual claims, groups semantically similar claims, removes duplicates while preserving provenance, and performs LLM synthesis.

### Selected-Answer Evaluation Engine

Evaluates **only** the answer produced by the currently selected strategy:
- **Faithfulness**: Groundedness of claims against retrieved context passages.
- **Answer Relevancy**: Direct alignment with the user's question.
- **Context Precision**: Ratio of relevant retrieved passages.
- **Context Recall**: Coverage of reference contexts (marked `unavailable` if no reference provided).
- **Answer Correctness**: Agreement with reference answer (marked `unavailable` if no reference provided).
- **Performance & Cost**: Retrieval latency, generation latency, total latency, token usage, and estimated cost.

---

## Directory Structure

```
.
├── backend/
│   ├── app/
│   │   ├── api/v1/         # REST API routers (KBs, sources, chat, evaluations, jobs)
│   │   ├── core/           # Config, security, SSRF validation
│   │   ├── database/       # SQLAlchemy models, session, migrations
│   │   ├── knowledge_bases/# Knowledge Base service
│   │   ├── sources/        # Source management service
│   │   ├── ingestion/      # Multi-source extractors (PDF, DOCX, TXT, PPTX, Web, YouTube)
│   │   ├── processing/     # Text cleaning & chunking with metadata
│   │   ├── indexing/       # Vector, Graph, and Lexical index services
│   │   ├── retrieval/      # Vector RAG, Graph RAG, GrepRAG, Hybrid RAG
│   │   ├── generation/     # LLM provider adapter, embeddings & prompt templates
│   │   ├── evaluation/     # Selected-answer evaluation engine & metrics
│   │   ├── conversations/  # Conversation sessions and message persistence
│   │   ├── jobs/           # Ingestion job background runner
│   │   └── schemas/        # Pydantic request/response schemas
│   ├── tests/              # Test suite
│   ├── requirements.txt    # Python dependencies
│   └── main.py             # FastAPI entry point
├── frontend-prototype/     # Operational one-page prototype UI
│   ├── src/
│   │   ├── index.html
│   │   ├── app.js
│   │   └── style.css
│   └── package.json
├── storage/                # Originals, extracted texts, vector & graph stores
├── docs/                   # Full API contract documentation
├── .env.example            # Environment variables template
├── .env                    # Active environment variables
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Quick Start

### 1. Requirements

- Python 3.10+ (Tested on Python 3.14)
- (Optional) Ripgrep (`rg`) for accelerated lexical search

### 2. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### 3. Environment Configuration

Copy `.env.example` to `.env` (already created):
```bash
cp .env.example .env
```
Add your `OPENAI_API_KEY` in `.env` if you wish to use live OpenAI models. If left blank, the platform automatically runs using the deterministic offline provider.

### 4. Run the Backend & Prototype

```bash
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

- **Prototype UI:** Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser.
- **Interactive API Docs (Swagger):** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc:** [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

---

## Running Tests

Run the test suite using pytest:

```bash
python -m pytest backend/tests -v
```
