from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_complaint_submission_is_locked_until_request_finishes():
    source = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    handler = source[source.index('$("#complaintForm").addEventListener("submit"'):source.index('\n$("#voiceBtn").addEventListener')]
    assert 'form.dataset.submitting==="true"' in handler
    assert 'submit.disabled=true' in handler
    assert 'finally{delete form.dataset.submitting' in handler
    assert 'submit.disabled=false' in handler


def test_api_request_handles_non_json_errors_and_clears_expired_identity():
    source = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    request = source[source.index('async function request('):source.index('\nlet currentRole')]
    assert 'r.headers.get("content-type")' in request
    assert 'await r.text()' in request
    assert 'Request failed (${r.status})' in request
    assert 'sessionStorage.removeItem("civicresolve_anonymous")' in request
