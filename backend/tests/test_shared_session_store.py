import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import main


class PersistentSharedSessionTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.db_patch = patch.object(main, 'DB', self.path)
        self.db_patch.start()
        self.redis_patch = patch.dict(os.environ, {'SESSION_REDIS_URL': ''})
        self.redis_patch.start()
        self.cache_before = dict(main.AUTH_SESSIONS)
        main.AUTH_SESSIONS.clear()
        main.init_db()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.AUTH_SESSIONS.clear()
        main.AUTH_SESSIONS.update(self.cache_before)
        self.redis_patch.stop()
        self.db_patch.stop()
        try:
            os.remove(self.path)
        except OSError:
            pass

    def test_session_survives_process_local_cache_loss(self):
        token = 'opaque-test-bearer-token'
        session = {'role': 'citizen', 'identifier': 'persist@example.test',
                   'department': '', 'anonymous': False, 'expires': time.time() + 3600}
        main._store_auth_session(token, session)
        main.AUTH_SESSIONS.clear()  # simulate a worker restart / another worker
        self.assertEqual(main.resolve_session('Bearer ' + token), session)

    def test_database_stores_only_token_digest(self):
        token = 'never-store-this-raw-token'
        main._store_auth_session(token, {'role': 'supervisor', 'expires': time.time() + 3600})
        with sqlite3.connect(self.path) as conn:
            row = conn.execute('SELECT token_hash,session_json FROM auth_sessions').fetchone()
        self.assertNotEqual(row[0], token)
        self.assertNotIn(token, row[1])

    def test_logout_revokes_persistent_session(self):
        token = 'logout-test-token'
        main._store_auth_session(token, {'role': 'citizen', 'expires': time.time() + 3600})
        main.AUTH_SESSIONS.clear()
        response = self.client.post('/api/auth/logout', headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(main.resolve_session('Bearer ' + token))

    def test_expired_persistent_session_is_rejected(self):
        token = 'expired-test-token'
        main._store_auth_session(token, {'role': 'citizen', 'expires': time.time() - 1})
        main.AUTH_SESSIONS.clear()
        self.assertIsNone(main.resolve_session('Bearer ' + token))


if __name__ == '__main__':
    unittest.main()
