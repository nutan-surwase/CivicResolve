import agentic


def test_corpus_hash_changes_when_historical_relevance_metadata_changes():
    base = {'id': 'H1', 'text': 'Water leakage near school', 'cat': 'WATER', 'loc': 'Nanded', 'resolution': 'Repaired', 'days': 2}
    changed = dict(base, cat='ELECTRICITY')
    assert agentic._vector_corpus_hash([base]) != agentic._vector_corpus_hash([changed])
    changed = dict(base, resolution='')
    assert agentic._vector_corpus_hash([base]) != agentic._vector_corpus_hash([changed])


def test_unresolved_historical_case_is_not_used_as_auto_resolution_precedent():
    cat = {'id': 'WATER', 'sensitive': False, 'identity_hiding': False, 'auto': True, 'name': 'Water', 'dept': 'Water Department'}
    ex = {'sensitive': False}
    retrieved = [{'case_id': 'H1', 'category': 'WATER', 'similarity': 0.91,
                  'resolution': '', 'is_resolved': False, 'relevance_valid': True}]
    result = agentic.policy_gate(cat, ex, 0.95, retrieved, 'water leakage')
    assert result['rule'] == 'R-NO-PRECEDENT'
    assert result['decision'] == 'ROUTED'


def test_invalid_historical_case_is_not_used_as_precedent():
    cat = {'id': 'WATER', 'sensitive': False, 'identity_hiding': False, 'auto': True, 'name': 'Water', 'dept': 'Water Department'}
    ex = {'sensitive': False}
    retrieved = [{'case_id': 'H1', 'category': 'WATER', 'similarity': 0.95,
                  'resolution': 'Repaired', 'is_resolved': True, 'relevance_valid': False}]
    result = agentic.policy_gate(cat, ex, 0.95, retrieved, 'water leakage')
    assert result['rule'] == 'R-NO-PRECEDENT'


def test_hybrid_retrieval_ranks_matching_location_and_category_higher(monkeypatch):
    rows = [
        {'id': 'H1', 'text': 'Water leakage near road', 'cat': 'WATER', 'loc': 'Nanded, Degloor',
         'resolution': 'Pipe repaired', 'days': 2, 'submitted_at': '2026-11-20T00:00:00'},
        {'id': 'H2', 'text': 'Water leakage near road', 'cat': 'WATER', 'loc': 'Pune, Haveli',
         'resolution': 'Pipe repaired', 'days': 2, 'submitted_at': '2026-11-20T00:00:00'},
    ]
    matrix = __import__('numpy').array([[1.0, 0.0], [1.0, 0.0]], dtype='float32')
    monkeypatch.setattr(agentic, 'history_index', lambda mode: (matrix, rows))
    found = agentic.retrieve(__import__('numpy').array([1.0, 0.0], dtype='float32'), 'local',
                             query_location='Nanded, Degloor', query_category='WATER',
                             reference_time=agentic.datetime(2026, 12, 1))
    assert found[0]['case_id'] == 'H1'
    assert found[0]['geographic_score'] > found[1]['geographic_score']
    assert found[0]['category_match'] is True


def test_temporal_score_prefers_recent_cases_but_keeps_old_cases():
    ref = agentic.datetime(2026, 12, 1)
    recent = agentic._temporal_score('2026-11-30T00:00:00', ref)
    older = agentic._temporal_score('2023-01-01T00:00:00', ref)
    assert recent > older > 0
    assert agentic._temporal_score('', ref) is None


def test_geographic_matching_is_neutral_when_location_missing():
    assert agentic._geo_match('', 'Nanded') is None
    assert agentic._geo_match('Nanded', '') is None
    assert agentic._geo_match('Nanded Degloor', 'Nanded Degloor') == 1.0
