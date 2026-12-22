import sqlite3
import numpy as np
import agentic


def test_local_vectors_persist_in_sqlite_and_reload_without_reembedding(tmp_path, monkeypatch):
    original_db = agentic.DB
    original_history = agentic.STORE.history
    original_index = agentic._INDEX.copy()
    try:
        agentic.DB = str(tmp_path / 'persistent-vectors.db')
        agentic.STORE.history = [
            {'id': 'H001', 'text': 'Water pipeline leakage near school', 'cat': 'WATER', 'loc': 'Nanded', 'days': 2, 'resolution': 'Repaired'},
            {'id': 'H002', 'text': 'Garbage collection is delayed', 'cat': 'SANITATION', 'loc': 'Nanded', 'days': 3, 'resolution': 'Collected'},
        ]
        agentic._INDEX.clear()
        agentic.init_agent_db()
        first_matrix, first_rows = agentic.history_index('local')
        assert first_matrix.shape == (2, 512)
        with sqlite3.connect(agentic.DB) as conn:
            assert conn.execute('SELECT COUNT(*) FROM rag_vectors').fetchone()[0] == 2

        agentic._INDEX.clear()
        def should_not_reembed(_text):
            raise AssertionError('Expected vectors to load from persistent SQLite storage')
        monkeypatch.setattr(agentic, '_local_embed', should_not_reembed)
        loaded_matrix, loaded_rows = agentic.history_index('local')
        assert np.array_equal(first_matrix, loaded_matrix)
        assert [r['id'] for r in loaded_rows] == [r['id'] for r in first_rows]
    finally:
        agentic.DB = original_db
        agentic.STORE.history = original_history
        agentic._INDEX.clear()
        agentic._INDEX.update(original_index)


def test_changed_history_corpus_gets_separate_persistent_vectors(tmp_path):
    original_db = agentic.DB
    original_history = agentic.STORE.history
    original_index = agentic._INDEX.copy()
    try:
        agentic.DB = str(tmp_path / 'corpus-versioning.db')
        agentic.STORE.history = [{'id': 'H001', 'text': 'Water issue', 'cat': 'WATER', 'loc': 'Nanded', 'days': 1, 'resolution': ''}]
        agentic._INDEX.clear()
        agentic.init_agent_db()
        agentic.history_index('local')
        agentic.STORE.history = [{'id': 'H001', 'text': 'Electricity outage', 'cat': 'ELECTRICITY', 'loc': 'Nanded', 'days': 1, 'resolution': ''}]
        agentic._INDEX.clear()
        agentic.history_index('local')
        with sqlite3.connect(agentic.DB) as conn:
            assert conn.execute('SELECT COUNT(DISTINCT corpus_hash) FROM rag_vectors').fetchone()[0] == 2
            assert conn.execute('SELECT COUNT(*) FROM rag_vectors').fetchone()[0] == 2
    finally:
        agentic.DB = original_db
        agentic.STORE.history = original_history
        agentic._INDEX.clear()
        agentic._INDEX.update(original_index)
