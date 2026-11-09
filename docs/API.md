# Multi-Strategy RAG Platform API Documentation

Base URL: `http://127.0.0.1:8000/api/v1`
Interactive Swagger UI: `http://127.0.0.1:8000/docs`
ReDoc: `http://127.0.0.1:8000/redoc`

---

## 1. Knowledge Base Endpoints

### Create a Knowledge Base
- **POST** `/knowledge-bases`
- **Request Body:**
```json
{
  "name": "Machine Learning Research",
  "description": "Papers and lectures on neural network architectures.",
  "settings": {}
}
```
- **Response:** `201 Created`
```json
{
  "id": "kb_1a2b3c4d5e6f",
  "name": "Machine Learning Research",
  "description": "Papers and lectures on neural network architectures.",
  "status": "ready",
  "settings": {},
  "source_count": 0,
  "chunk_count": 0,
  "created_at": "2026-11-09T18:00:00Z",
  "updated_at": "2026-11-09T18:00:00Z"
}
```

### List Knowledge Bases
- **GET** `/knowledge-bases`

### Get Knowledge Base Details
- **GET** `/knowledge-bases/{kb_id}`

### Update Knowledge Base
- **PATCH** `/knowledge-bases/{kb_id}`

### Delete Knowledge Base
- **DELETE** `/knowledge-bases/{kb_id}`
- *Note:* Cleans up all sources, chunks, vector embeddings, graph facts, and lexical search files for this Knowledge Base.

---

## 2. Source and Ingestion Endpoints

### Upload Document
- **POST** `/knowledge-bases/{kb_id}/sources/files`
- **Form Data:** `file`: `binary` (.pdf, .docx, .txt, .pptx)
- **Response:** `201 Created`

### Add Website URL
- **POST** `/knowledge-bases/{kb_id}/sources/url`
- **Request Body:**
```json
{
  "url": "https://en.wikipedia.org/wiki/Overfitting"
}
```

### Add YouTube Video
- **POST** `/knowledge-bases/{kb_id}/sources/youtube`
- **Request Body:**
```json
{
  "url": "https://www.youtube.com/watch?v=aircAruvnKk"
}
```

### List Sources for a Knowledge Base
- **GET** `/knowledge-bases/{kb_id}/sources`

### Get Source Details
- **GET** `/sources/{source_id}`

### Delete Source
- **DELETE** `/sources/{source_id}`
- *Note:* Invalidates chunks, vectors, graph edges, and lexical entries for this source.

### Trigger Ingestion Job
- **POST** `/knowledge-bases/{kb_id}/ingestion-jobs`
- **Response:** `200 OK`
```json
{
  "job_id": "job_9876543210ab",
  "knowledge_base_id": "kb_1a2b3c4d5e6f",
  "status": "pending",
  "total_sources": 3,
  "processed_sources": 0,
  "failed_sources": 0,
  "error_message": null
}
```

### Check Ingestion Job Status
- **GET** `/jobs/{job_id}`
- **Statuses:** `pending`, `extracting`, `processing`, `indexing`, `completed`, `failed`, `partially_failed`.

---

## 3. Chat and Retrieval Endpoints

### Run Strategy Query
- **POST** `/chat/query`
- **Request Body:**
```json
{
  "knowledge_base_id": "kb_1a2b3c4d5e6f",
  "question": "What causes overfitting and how can it be mitigated?",
  "strategy": "hybrid",
  "conversation_id": "conv_123456",
  "settings": {
    "top_k": 5
  }
}
```
- **Allowed `strategy` values:**
  - `vector`: Semantic vector similarity search
  - `graph`: Knowledge graph entity traversal and provenance retrieval
  - `grep`: Lexical exact term and pattern search
  - `hybrid`: Answer-level fusion with semantic claim grouping and LLM synthesis
- **Response:**
```json
{
  "answer_id": "ans_abcdef123456",
  "conversation_id": "conv_123456",
  "knowledge_base_id": "kb_1a2b3c4d5e6f",
  "question": "What causes overfitting and how can it be mitigated?",
  "strategy": "hybrid",
  "answer": "Overfitting occurs when a model learns noise in training data...",
  "citations": [
    {
      "source_id": "src_123",
      "source_name": "regularization.pdf",
      "source_type": "document",
      "page_number": 4,
      "snippet": "Overfitting can be reduced by L2 regularization..."
    }
  ],
  "retrieved_evidence": [...],
  "timings": {
    "retrieval_ms": 12.4,
    "generation_ms": 350.2,
    "total_ms": 362.6
  },
  "token_usage": {
    "input_tokens": 420,
    "output_tokens": 85,
    "total_tokens": 505,
    "cost_usd": 0.000114
  },
  "branch_summaries": [
    { "strategy": "vector", "status": "success", "latency_ms": 180.5, "evidence_count": 5 },
    { "strategy": "graph", "status": "success", "latency_ms": 195.2, "evidence_count": 4 },
    { "strategy": "grep", "status": "success", "latency_ms": 95.0, "evidence_count": 3 }
  ],
  "claims": [
    {
      "claim_id": "clm_1",
      "canonical_text": "Regularization helps prevent overfitting.",
      "branches": ["vector", "graph"],
      "supporting_chunk_ids": ["chk_1", "chk_2"]
    }
  ],
  "warnings": []
}
```

---

## 4. Evaluation Endpoints

### Evaluate an Answer
- **POST** `/evaluations`
- **Request Body:**
```json
{
  "answer_id": "ans_abcdef123456",
  "reference_answer": "Overfitting is caused by excessive parameters and mitigated by dropout and regularization.",
  "reference_contexts": ["Regularization techniques control variance."]
}
```
- *Note:* If reference answer or reference contexts are omitted, `answer_correctness` and `context_recall` are marked `unavailable` rather than returning fabricated scores.
- **Response:**
```json
{
  "evaluation_id": "eval_789abc",
  "answer_id": "ans_abcdef123456",
  "strategy": "hybrid",
  "metrics": [
    {
      "metric_name": "faithfulness",
      "metric_value": 0.95,
      "metric_status": "evaluated",
      "category": "grounding"
    },
    {
      "metric_name": "answer_relevancy",
      "metric_value": 0.92,
      "metric_status": "evaluated",
      "category": "answer"
    },
    {
      "metric_name": "context_precision",
      "metric_value": 0.80,
      "metric_status": "evaluated",
      "category": "retrieval"
    },
    {
      "metric_name": "context_recall",
      "metric_value": null,
      "metric_status": "unavailable",
      "category": "retrieval"
    },
    {
      "metric_name": "answer_correctness",
      "metric_value": null,
      "metric_status": "unavailable",
      "category": "answer"
    },
    {
      "metric_name": "total_latency",
      "metric_value": 362.6,
      "metric_status": "evaluated",
      "category": "performance"
    }
  ],
  "warnings": ["Context recall unavailable: reference contexts not supplied."]
}
```

### Get Evaluation by ID
- **GET** `/evaluations/{evaluation_id}`

### Get Evaluation for an Answer
- **GET** `/answers/{answer_id}/evaluation`
