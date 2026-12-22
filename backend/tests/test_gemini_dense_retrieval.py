import numpy as np
import agentic

class FakeResponse:
    def raise_for_status(self): pass
    def json(self):
        return {"embeddings": [{"values": [3.0, 4.0]}]}

def test_gemini_embedding_uses_requested_retrieval_task_type(monkeypatch):
    captured = {}
    def fake_post(url, **kwargs):
        captured.update(kwargs["json"]["requests"][0])
        return FakeResponse()
    monkeypatch.setattr(agentic.httpx, "post", fake_post)
    monkeypatch.setattr(agentic, "GEMINI_KEY", "valid-test-key")
    vectors = agentic._gemini_embed(["water supply issue"], task_type="RETRIEVAL_DOCUMENT")
    assert captured["taskType"] == "RETRIEVAL_DOCUMENT"
    assert captured["model"] == f"models/{agentic.EMBED_MODEL}"
    assert np.allclose(vectors[0], np.array([0.6, 0.8], dtype=np.float32))

def test_gemini_embedding_rejects_unknown_task_type():
    try:
        agentic._gemini_embed(["test"], task_type="SEMANTIC_SIMILARITY")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Expected unsupported task type to be rejected")

def test_history_index_uses_document_task_for_gemini(monkeypatch, tmp_path):
    original_db, original_history = agentic.DB, agentic.STORE.history
    original_index = agentic._INDEX.copy()
    try:
        agentic.DB = str(tmp_path / "gemini-vectors.db")
        agentic.STORE.history = [{"id":"H1", "text":"Water pipe leakage", "cat":"WATER", "loc":"Nanded", "days":2, "resolution":"Fixed"}]
        agentic._INDEX.clear()
        agentic.init_agent_db()
        seen = []
        monkeypatch.setattr(agentic, "_gemini_embed", lambda texts, task_type="RETRIEVAL_QUERY": (seen.append(task_type) or [np.array([1.0, 0.0], dtype=np.float32)]))
        matrix, rows = agentic.history_index("gemini")
        assert seen == ["RETRIEVAL_DOCUMENT"]
        assert matrix.shape == (1, 2)
        assert rows[0]["id"] == "H1"
    finally:
        agentic.DB, agentic.STORE.history = original_db, original_history
        agentic._INDEX.clear(); agentic._INDEX.update(original_index)
