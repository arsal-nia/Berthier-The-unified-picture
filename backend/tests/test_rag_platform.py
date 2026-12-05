import pytest
from fastapi.testclient import TestClient
from app.core.config import settings
from app.database.session import init_db, SessionLocal
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.vector.strategy import VectorRAGStrategy
from app.retrieval.graph.strategy import GraphRAGStrategy
from app.retrieval.grep.strategy import GrepRAGStrategy
from app.retrieval.hybrid.strategy import HybridRAGStrategy
from backend.main import app

@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c

@pytest.fixture(scope="module")
def db_session():
    init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"

def test_knowledge_base_crud(client):
    # Create KB
    res = client.post("/api/v1/knowledge-bases", json={"name": "Test KB", "description": "Testing CRUD"})
    assert res.status_code == 201
    kb_id = res.json()["id"]

    # Get KB
    res = client.get(f"/api/v1/knowledge-bases/{kb_id}")
    assert res.status_code == 200
    assert res.json()["name"] == "Test KB"

    # List KBs
    res = client.get("/api/v1/knowledge-bases")
    assert res.status_code == 200
    assert any(k["id"] == kb_id for k in res.json())

    # Patch KB
    res = client.patch(f"/api/v1/knowledge-bases/{kb_id}", json={"name": "Updated Test KB"})
    assert res.status_code == 200
    assert res.json()["name"] == "Updated Test KB"

    # Delete KB
    res = client.delete(f"/api/v1/knowledge-bases/{kb_id}")
    assert res.status_code == 204

def test_end_to_end_ingestion_and_strategies(db_session, client):
    # 1. Create a Knowledge Base
    kb_res = client.post("/api/v1/knowledge-bases", json={"name": "ML Concepts", "description": "RAG Testing KB"})
    kb_id = kb_res.json()["id"]

    # 2. Create a test text file source
    sample_text = (
        "Machine Learning is a subset of artificial intelligence. "
        "Neural networks can suffer from overfitting when trained on small datasets. "
        "Regularization techniques such as L2 weight decay reduce overfitting. "
        "Batch normalization accelerates neural network training."
    )
    test_file_path = settings.TEMP_DIR / "sample_ml.txt"
    with open(test_file_path, "w", encoding="utf-8") as f:
        f.write(sample_text)

    # 3. Add file source to KB
    with open(test_file_path, "rb") as f:
        source_res = client.post(
            f"/api/v1/knowledge-bases/{kb_id}/sources/files",
            files={"file": ("sample_ml.txt", f, "text/plain")}
        )
    assert source_res.status_code == 201
    source_id = source_res.json()["id"]

    # 4. Run ingestion pipeline
    pipeline = IngestionPipeline(db_session)
    ingest_res = pipeline.process_source(source_id)
    assert ingest_res["status"] == "completed"
    assert ingest_res["chunk_count"] > 0

    # 5. Test Vector RAG
    vector_strat = VectorRAGStrategy(db_session)
    vec_result = vector_strat.run("What causes overfitting?", kb_id, {"top_k": 3})
    assert vec_result.strategy_name == "vector"
    assert len(vec_result.retrieved_chunks) > 0
    assert len(vec_result.answer) > 0
    assert len(vec_result.citations) > 0

    # 6. Test Graph RAG
    graph_strat = GraphRAGStrategy(db_session)
    graph_result = graph_strat.run("What causes overfitting?", kb_id, {"graph_depth": 2})
    assert graph_strat is not None
    assert graph_result.strategy_name == "graph"
    assert len(graph_result.answer) > 0

    # 7. Test GrepRAG
    grep_strat = GrepRAGStrategy(db_session)
    grep_result = grep_strat.run("overfitting regularization", kb_id, {"max_grep_matches": 5})
    assert grep_result.strategy_name == "grep"
    assert len(grep_result.answer) > 0
    assert len(grep_result.retrieved_chunks) > 0

    # 8. Test Hybrid RAG (Answer-Level Fusion)
    hybrid_strat = HybridRAGStrategy(db_session)
    hybrid_result = hybrid_strat.run("How to prevent overfitting?", kb_id, {})
    assert hybrid_result.strategy_name == "hybrid"
    assert len(hybrid_result.answer) > 0
    assert "branch_summaries" in hybrid_result.metadata
    assert len(hybrid_result.metadata["branch_summaries"]) == 3

    # 9. Test Chat Query Endpoint via API
    chat_payload = {
        "knowledge_base_id": kb_id,
        "question": "What is overfitting?",
        "strategy": "hybrid",
        "settings": {"top_k": 3}
    }
    chat_res = client.post("/api/v1/chat/query", json=chat_payload)
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    assert chat_data["strategy"] == "hybrid"
    answer_id = chat_data["answer_id"]
    assert answer_id is not None

    # 10. Test Evaluation Engine on the generated answer
    eval_payload = {
        "answer_id": answer_id,
        "reference_answer": "Overfitting happens when neural networks memorize training data instead of generalizing.",
        "reference_contexts": ["Regularization techniques reduce overfitting."]
    }
    eval_res = client.post("/api/v1/evaluations", json=eval_payload)
    assert eval_res.status_code == 201
    eval_data = eval_res.json()
    assert eval_data["answer_id"] == answer_id
    metrics = {m["metric_name"]: m for m in eval_data["metrics"]}
    assert "faithfulness" in metrics
    assert "answer_relevancy" in metrics
    assert "context_precision" in metrics
    assert "context_recall" in metrics
    assert "answer_correctness" in metrics
    assert metrics["faithfulness"]["metric_status"] == "evaluated"
    assert metrics["answer_correctness"]["metric_status"] == "evaluated"

    # 11. Test Evaluation with missing references -> marks status unavailable
    eval_no_ref_res = client.post("/api/v1/evaluations", json={"answer_id": answer_id})
    assert eval_no_ref_res.status_code == 201
    no_ref_metrics = {m["metric_name"]: m for m in eval_no_ref_res.json()["metrics"]}
    assert no_ref_metrics["context_recall"]["metric_status"] == "unavailable"
    assert no_ref_metrics["answer_correctness"]["metric_status"] == "unavailable"

    # Cleanup KB and temporary test file
    del_res = client.delete(f"/api/v1/knowledge-bases/{kb_id}")
    assert del_res.status_code == 204
    if test_file_path.exists():
        test_file_path.unlink()


def test_evaluation_records_actual_model_used(db_session, client, monkeypatch):
    """AUD-03: evaluation_model metadata must reflect the model actually used, not EVALUATION_MODEL."""
    from app.evaluation.engine import EvaluationEngine
    from app.generation.llm_client import llm_client, LLMResponse

    kb_res = client.post("/api/v1/knowledge-bases", json={"name": "Eval Model Test KB", "description": "AUD-03"})
    assert kb_res.status_code == 201
    kb_id = kb_res.json()["id"]

    try:
        # Insert a minimal conversation + assistant message via chat query (empty KB returns no-context answer)
        chat_res = client.post("/api/v1/chat/query", json={
            "knowledge_base_id": kb_id,
            "question": "Test question for evaluation model metadata?",
            "strategy": "vector",
        })
        assert chat_res.status_code == 200
        answer_id = chat_res.json()["answer_id"]

        # Deliberately set EVALUATION_MODEL != LLM_MODEL
        monkeypatch.setattr(settings, "EVALUATION_MODEL", "configured-but-unused-eval-model")
        monkeypatch.setattr(llm_client, "model", "actual-llm-model-used")

        # 1. Verify live-like LLMResponse reports the actual model used
        def fake_generate(system_prompt, user_prompt, temperature=0.1, response_format=None):
            if "faithfulness" in system_prompt.lower():
                return LLMResponse('{"faithfulness_score": 0.91, "reason": "ok"}', model=llm_client.model)
            return LLMResponse('{"relevancy_score": 0.88, "reason": "ok"}', model=llm_client.model)

        monkeypatch.setattr(llm_client, "generate", fake_generate)
        engine = EvaluationEngine(db_session)
        eval_res = engine.evaluate_answer(answer_id=answer_id)
        assert eval_res.evaluation_model == "actual-llm-model-used"
        assert eval_res.evaluation_model != settings.EVALUATION_MODEL

        fetched = engine.get_evaluation(eval_res.evaluation_id)
        assert fetched is not None
        assert fetched.evaluation_model == "actual-llm-model-used"

        # 2. Verify offline simulator fallback reports 'offline-simulator'
        monkeypatch.undo()
        monkeypatch.setattr(settings, "EVALUATION_MODEL", "configured-but-unused-eval-model")
        monkeypatch.setattr(llm_client, "api_key", None)
        offline_res = engine.evaluate_answer(answer_id=answer_id)
        assert offline_res.evaluation_model == "offline-simulator"
    finally:
        client.delete(f"/api/v1/knowledge-bases/{kb_id}")
