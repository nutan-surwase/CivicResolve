import os
from unittest.mock import patch

import agentic


def test_demo_invalid_department_urls_are_never_used():
    with patch.dict(os.environ, {}, clear=False), patch.object(agentic, "WEBHOOK_URL", ""):
        for key in list(os.environ):
            if key.startswith("DEPARTMENT_WEBHOOK_"):
                os.environ.pop(key, None)
        assert agentic.department_endpoint("D001") is None


def test_department_specific_https_endpoint_is_selected():
    with patch.dict(os.environ, {"DEPARTMENT_WEBHOOK_D001": "https://dept.example.org/work-orders"}), patch.object(agentic, "WEBHOOK_URL", ""):
        assert agentic.department_endpoint("D001") == "https://dept.example.org/work-orders"


def test_insecure_or_invalid_department_endpoint_is_rejected():
    with patch.dict(os.environ, {"DEPARTMENT_WEBHOOK_D001": "http://dept.example.org/hook"}), patch.object(agentic, "WEBHOOK_URL", ""):
        assert agentic.department_endpoint("D001") is None
    with patch.dict(os.environ, {"DEPARTMENT_WEBHOOK_D001": "https://dept.example.invalid/hook"}), patch.object(agentic, "WEBHOOK_URL", ""):
        assert agentic.department_endpoint("D001") is None


def test_work_order_without_endpoint_is_retained_locally_not_reported_delivered():
    agentic.STORE.load()
    with patch.object(agentic, "WEBHOOK_URL", ""):
        with agentic.db() as conn:
            before = conn.execute("SELECT COUNT(*) FROM webhook_outbox").fetchone()[0]
            result = agentic.dispatch(conn, "CR-LOCAL-ONLY", "CASE_CREATED", "D002", None, {"summary": "test"})
            assert result["status"] == "not_configured"
            assert result["delivery"] == "local-mock-only"
            assert result["endpoint_configured"] is False
            assert conn.execute("SELECT COUNT(*) FROM webhook_outbox").fetchone()[0] == before


def test_webhook_authentication_headers_are_signed_and_idempotent():
    import hashlib
    import hmac
    import json

    payload = json.dumps({"event": "CASE_CREATED", "work_order_id": "WO-CR-123"}).encode()
    env = {
        "DEPARTMENT_WEBHOOK_D001_TOKEN": "demo-bearer-token-for-test",
        "DEPARTMENT_WEBHOOK_D001_SECRET": "demo-hmac-secret-for-test",
    }
    with patch.dict(os.environ, env):
        headers = agentic.department_webhook_headers("D001", payload, "CASE_CREATED")
    expected = hmac.new(env["DEPARTMENT_WEBHOOK_D001_SECRET"].encode(), payload, hashlib.sha256).hexdigest()
    assert headers["Authorization"] == "Bearer " + env["DEPARTMENT_WEBHOOK_D001_TOKEN"]
    assert headers["X-CivicResolve-Signature"] == "sha256=" + expected
    assert headers["X-Idempotency-Key"] == agentic.department_webhook_headers("D001", payload, "CASE_CREATED")["X-Idempotency-Key"]


def test_webhook_headers_do_not_expose_credentials_in_payload_or_signature():
    import json
    payload = json.dumps({"event": "CASE_CREATED", "work_order_id": "WO-CR-456"}).encode()
    with patch.dict(os.environ, {"DEPARTMENT_WEBHOOK_D002_TOKEN": "secret-token-123456", "DEPARTMENT_WEBHOOK_D002_SECRET": "secret-signing-key-123456"}):
        headers = agentic.department_webhook_headers("D002", payload, "CASE_CREATED")
    assert "secret-token" not in payload.decode()
    assert "secret-signing-key" not in str(headers)
    assert headers["X-Idempotency-Key"]


def test_worker_sends_idempotency_and_hmac_headers():
    import json
    import hmac
    import hashlib
    env = {
        "DEPARTMENT_WEBHOOK_D002_TOKEN": "unit-test-token-001",
        "DEPARTMENT_WEBHOOK_D002_SECRET": "unit-test-secret-001",
    }
    with patch.dict(os.environ, env), patch.object(agentic, "WEBHOOK_URL", "https://dept.example.org/work-orders"):
        with agentic.db() as conn:
            agentic.dispatch(conn, "CR-HEADER-001", "CASE_CREATED", "Water Supply Department", None, {"summary": "test"})
        with agentic.db() as conn:
            conn.execute("UPDATE webhook_outbox SET next_attempt_at=0")
        class Accepted:
            status_code = 202
            def raise_for_status(self):
                return None
        with patch("agentic.httpx.post", return_value=Accepted()) as sender:
            result = agentic.process_webhook_outbox()
        assert result["sent"] == 1
        kwargs = sender.call_args.kwargs
        body = kwargs["content"]
        headers = kwargs["headers"]
        assert headers["Authorization"] == "Bearer " + env["DEPARTMENT_WEBHOOK_D002_TOKEN"]
        expected = hmac.new(env["DEPARTMENT_WEBHOOK_D002_SECRET"].encode(), body, hashlib.sha256).hexdigest()
        assert headers["X-CivicResolve-Signature"] == "sha256=" + expected
        assert headers["X-Idempotency-Key"]


def test_worker_honours_numeric_retry_after_header():
    import time
    with patch.object(agentic, "WEBHOOK_URL", "https://dept.example.org/work-orders"):
        with agentic.db() as conn:
            agentic.dispatch(conn, "CR-RETRY-AFTER", "CASE_CREATED", "Water Supply Department", None, {"summary": "test"})
        with agentic.db() as conn:
            conn.execute("UPDATE webhook_outbox SET next_attempt_at=0")
        response = agentic.httpx.Response(429, headers={"Retry-After": "120"}, request=agentic.httpx.Request("POST", "https://dept.example.org/work-orders"))
        with patch("agentic.httpx.post", side_effect=agentic.httpx.HTTPStatusError("rate limited", request=response.request, response=response)):
            result = agentic.process_webhook_outbox()
        assert result["retrying"] == 1
        with agentic.db() as conn:
            row = conn.execute("SELECT next_attempt_at,attempts,status FROM webhook_outbox WHERE payload LIKE '%CR-RETRY-AFTER%' ORDER BY id DESC LIMIT 1").fetchone()
        assert row["status"] == "retry"
        assert row["attempts"] == 1
        assert row["next_attempt_at"] - time.time() >= 119
