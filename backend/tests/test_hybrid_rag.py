from unittest.mock import MagicMock, patch

from app.generation.llm_client import LLMResponse, llm_client
from app.retrieval.hybrid.claim_extractor import claim_extractor
from app.retrieval.hybrid.claim_grouper import ClaimGrouper
from app.retrieval.hybrid.strategy import HybridRAGStrategy
from app.retrieval.interfaces.strategy import RetrievalResult


def test_claim_extractor_filters_empty_grep_message(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("llm_client.generate should not be called for empty GrepRAG message")

    monkeypatch.setattr(llm_client, "generate", fail_if_called)

    claims = claim_extractor.extract_claims(
        "No exact lexical matches found in the knowledge base for the search terms.",
        "grep",
    )
    assert claims == []


def test_claim_grouper_populates_disagreements():
    grouper = ClaimGrouper()

    # Agreeing claims should have no disagreements
    agreed = grouper.group_claims([
        {"branch": "vector", "claims": ["Regularization reduces overfitting in neural networks."], "chunk_ids": ["c1"], "citations": ["doc.pdf"]},
        {"branch": "grep", "claims": ["Regularization reduces overfitting in neural networks."], "chunk_ids": ["c2"], "citations": ["doc.pdf"]},
    ])
    assert len(agreed) == 1
    assert agreed[0].to_dict()["disagreements"] is None

    # Negation conflict across branches
    neg_groups = grouper.group_claims([
        {"branch": "vector", "claims": ["Neural networks suffer from overfitting on small datasets."], "chunk_ids": ["c1"], "citations": ["a.pdf"]},
        {"branch": "grep", "claims": ["Neural networks do not suffer from overfitting on small datasets."], "chunk_ids": ["c2"], "citations": ["b.pdf"]},
    ])
    assert any(g.to_dict()["disagreements"] is not None for g in neg_groups)

    # Numeric conflict across branches
    num_groups = grouper.group_claims([
        {"branch": "vector", "claims": ["The model uses 3 hidden layers."], "chunk_ids": ["c1"], "citations": ["a.pdf"]},
        {"branch": "graph", "claims": ["The model uses 5 hidden layers."], "chunk_ids": ["c2"], "citations": ["b.pdf"]},
    ])
    assert any(g.to_dict()["disagreements"] is not None for g in num_groups)


def test_hybrid_citation_dedup_preserves_youtube_timestamps():
    db = MagicMock()
    strategy = HybridRAGStrategy(db)

    # AUD-12: unused strategy instances should not be initialized
    assert not hasattr(strategy, "vector_strategy")
    assert not hasattr(strategy, "graph_strategy")
    assert not hasattr(strategy, "grep_strategy")

    yt_cite_1 = {
        "source_id": "src_yt_1",
        "source_name": "Lecture Video",
        "source_type": "youtube",
        "chunk_id": "chk_1",
        "page_number": None,
        "timestamp": "00:15",
        "snippet": "First segment",
    }
    yt_cite_2 = {
        "source_id": "src_yt_1",
        "source_name": "Lecture Video",
        "source_type": "youtube",
        "chunk_id": "chk_2",
        "page_number": None,
        "timestamp": "01:45",
        "snippet": "Second segment",
    }

    vec_res = RetrievalResult(
        strategy_name="vector",
        answer="Regularization reduces overfitting.",
        retrieved_chunks=[{"chunk_id": "chk_1", "source_id": "src_yt_1", "source_name": "Lecture Video", "text": "First segment"}],
        citations=[yt_cite_1, yt_cite_2],
    )
    grep_res = RetrievalResult(
        strategy_name="grep",
        answer="No exact lexical matches found in the knowledge base for the search terms.",
        retrieved_chunks=[],
        citations=[],
    )
    graph_res = RetrievalResult(
        strategy_name="graph",
        answer="Regularization reduces overfitting.",
        retrieved_chunks=[{"chunk_id": "chk_1", "source_id": "src_yt_1", "source_name": "Lecture Video", "text": "First segment"}],
        citations=[dict(yt_cite_1)],
    )

    def fake_execute(strategy_cls, name, question, kb_id, config):
        mapping = {"vector": vec_res, "graph": graph_res, "grep": grep_res}
        return {"strategy": name, "success": True, "result": mapping[name], "latency_ms": 1.0, "error": None}

    with patch.object(strategy, "_execute_branch", side_effect=fake_execute), \
         patch("app.retrieval.hybrid.strategy.llm_client.generate", return_value=LLMResponse("Synthesized answer.")):
        result = strategy.run("How to reduce overfitting?", "kb_1", {})

    timestamps = [c["timestamp"] for c in result.citations]
    assert timestamps == ["00:15", "01:45"]
