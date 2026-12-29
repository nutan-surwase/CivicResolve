import os
import shutil
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import numpy as np
import main
import agentic


class OfficerOperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='civic-officer-')
        self.db_path = os.path.join(self.tmp, 'test.db')
        self.data_path = os.path.join(self.tmp, 'data')
        shutil.copytree(agentic.DATA, self.data_path)
        self.p_main_db = patch.object(main, 'DB', self.db_path)
        self.p_agent_db = patch.object(agentic, 'DB', self.db_path)
        self.p_data = patch.object(agentic, 'DATA', self.data_path)
        self.p_main_db.start(); self.p_agent_db.start(); self.p_data.start()
        main.init_db(); agentic.init_agent_db(); agentic.STORE.load()
        self.client = TestClient(main.app)
        response = self.client.post('/api/auth/login', json={
            'role':'officer', 'identifier':'officer@demo.gov', 'password':'Officer@123',
            'department':'Water Department'
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.headers = {'Authorization':'Bearer '+response.json()['access_token']}
        with patch.object(main, "DEMO_SUPERVISOR_ID", "supervisor@demo.gov"), patch.object(main, "DEMO_SUPERVISOR_PASSWORD", "Supervisor@123"):
            supervisor_response = self.client.post('/api/auth/login', json={
                'role':'supervisor', 'identifier':'supervisor@demo.gov', 'password':'Supervisor@123'
            })
        self.assertEqual(supervisor_response.status_code, 200, supervisor_response.text)
        self.supervisor_headers = {'Authorization':'Bearer '+supervisor_response.json()['access_token']}

    def tearDown(self):
        self.p_data.stop(); self.p_agent_db.stop(); self.p_main_db.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_dataset_upload_requires_officer_auth(self):
        response = self.client.post('/api/officer/datasets', files=[
            ('files', ('grievance_category_master.csv', b'category_id,category_name\nWATER,Water', 'text/csv'))
        ])
        self.assertEqual(response.status_code, 401)

    def test_invalid_dataset_is_rejected_without_changing_active_file(self):
        path = os.path.join(self.data_path, 'grievance_category_master.csv')
        with open(path, 'rb') as f: before = f.read()
        response = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
            ('files', ('grievance_category_master.csv', b'wrong,headers\nA,B', 'text/csv'))
        ])
        self.assertEqual(response.status_code, 400, response.text)
        with open(path, 'rb') as f: after = f.read()
        self.assertEqual(after, before)

    def test_semantically_invalid_category_dataset_is_rejected(self):
        path = os.path.join(self.data_path, 'grievance_category_master.csv')
        with open(path, 'rb') as f: before = f.read()
        response = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
            ('files', ('grievance_category_master.csv', b'category_id,category_name\nWATER,\n', 'text/csv'))
        ])
        self.assertEqual(response.status_code, 400, response.text)
        with open(path, 'rb') as f: after = f.read()
        self.assertEqual(after, before)

    def test_duplicate_dataset_aliases_are_rejected(self):
        content = b'category_id,category_name\nWATER,Water Supply\n'
        response = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
            ('files', ('master.csv', content, 'text/csv')),
            ('files', ('grievance_category_master.csv', content, 'text/csv')),
        ])
        self.assertEqual(response.status_code, 400)

    def test_successful_dataset_upload_reloads_store_and_writes_audit(self):
        content = b'category_id,category_name,responsible_department,sla_days,sensitive,identity_hiding,auto_resolution\nWATER,Water Supply,Water Department,4,false,false,false\n'
        sla_content = b'department_id,department_name,sla_days\nD01,Water Department,4\n'
        agentic._CACHE['stale-test-cache'] = (0, {'old': True})
        with patch.object(agentic, 'history_index', return_value=(np.zeros((1, 1), dtype=np.float32), [])):
            response = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
                ('files', ('grievance_category_master.csv', content, 'text/csv')),
                ('files', ('department_slas.csv', sla_content, 'text/csv'))
            ])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['datasets'][0]['rows'], 1)
        
        uploaded_path = os.path.join(self.data_path, 'grievance_category_master.csv')
        with open(uploaded_path, encoding='utf-8-sig') as f: uploaded_text = f.read()
        self.assertIn('Water Supply', uploaded_text)
        self.assertIn(',4,', uploaded_text)
        agentic.STORE.load()
        self.assertEqual(agentic.STORE.cats['WATER']['sla'], 4.0)
        self.assertNotIn('stale-test-cache', agentic._CACHE)
        with main.db() as conn:
            row = conn.execute("SELECT action FROM audit WHERE action='DATASETS_RELOADED'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(response.json()['categories'], 1)

    def test_failed_dataset_reload_restores_previous_file(self):
        path = os.path.join(self.data_path, 'grievance_category_master.csv')
        with open(path, 'rb') as f: before = f.read()
        content = b'category_id,category_name,responsible_department,sla_days\nNEW,New Category,Water Department,2\n'
        with patch.object(agentic.STORE, 'load', side_effect=[RuntimeError('forced test failure'), None]), \
             patch.object(agentic, 'history_index', return_value=(np.zeros((1, 1), dtype=np.float32), [])):
            response = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
                ('files', ('grievance_category_master.csv', content, 'text/csv'))
            ])
        self.assertEqual(response.status_code, 400, response.text)
        with open(path, 'rb') as f: after = f.read()
        self.assertEqual(after, before)


    def test_officer_cannot_upload_datasets_but_supervisor_can(self):
        content = b'category_id,category_name,responsible_department,sla_days\nWATER,Water Supply,Water Department,4\n'
        denied = self.client.post('/api/officer/datasets', headers=self.headers, files=[
            ('files', ('grievance_category_master.csv', content, 'text/csv'))
        ])
        self.assertEqual(denied.status_code, 403)
        allowed = self.client.post('/api/officer/datasets', headers=self.supervisor_headers, files=[
            ('files', ('grievance_category_master.csv', content, 'text/csv'))
        ])
        self.assertEqual(allowed.status_code, 200, allowed.text)

    def test_human_review_resolution_requires_note_and_records_audit(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, 'Protected Citizen', 'English', 'SAFETY',
                                     'Harassment complaint requiring review', 'Ward 7', 'High', seed=True)
        no_note = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.supervisor_headers,
                                   json={'action':'resolve','resolution':' '})
        self.assertEqual(no_note.status_code, 400)
        with main.db() as conn:
            status = conn.execute('SELECT status FROM grievances WHERE id=?', (gid,)).fetchone()['status']
        self.assertEqual(status, 'Human Review')
        resolved = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.supervisor_headers,
                                    json={'action':'resolve','resolution':'Reviewed and corrective action completed.'})
        self.assertEqual(resolved.status_code, 200, resolved.text)
        self.assertEqual(resolved.json()['ticket']['status'], 'Resolved')


    def test_officer_cannot_review_another_department_ticket(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, 'Protected Citizen', 'English', 'SAFETY',
                                     'Harassment complaint requiring review', 'Ward 9', 'High', seed=True)
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.headers,
                                    json={'action':'approve'})
        self.assertEqual(response.status_code, 403)
        with main.db() as conn:
            row = conn.execute('SELECT status FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['status'], 'Human Review')

    def test_unknown_category_override_is_rejected_without_mutation(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, 'Citizen', 'English', 'WATER',
                                     'Water supply stopped in Ward 7', 'Ward 7', 'High', seed=True)
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.headers,
                                    json={'action':'override_category','category_id':'NOT_A_REAL_CATEGORY'})
        self.assertEqual(response.status_code, 400)
        with main.db() as conn:
            row = conn.execute('SELECT category_id FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['category_id'], 'WATER')


    def test_supervisor_can_reroute_and_audit_department_change(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, 'Routing Citizen', 'English', 'WATER',
                                     'Water supply stopped in Ward 22', 'Ward 22', 'High', seed=True)
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.supervisor_headers,
                                    json={'action':'override_category','category_id':'ELECTRICITY'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['ticket']['department'], 'Electricity Distribution Department')
        with main.db() as conn:
            row = conn.execute('SELECT category_id,department,status FROM grievances WHERE id=?', (gid,)).fetchone()
            audit = conn.execute("SELECT actor,action,reasoning FROM audit WHERE grievance_id=? ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
        self.assertEqual(row['category_id'], 'ELECTRICITY')
        self.assertEqual(row['department'], 'Electricity Distribution Department')
        self.assertEqual(audit['actor'], 'HUMAN_SUPERVISOR')
        self.assertEqual(audit['action'], 'CATEGORY_OVERRIDDEN')
        self.assertIn('Electricity Distribution Department', audit['reasoning'])

    def test_officer_cannot_reroute_own_case_to_another_department(self):
        with main.db() as conn:
            gid = main.add_grievance(conn, 'Routing Citizen', 'English', 'WATER',
                                     'Water supply stopped in Ward 23', 'Ward 23', 'High', seed=True)
        response = self.client.post(f'/api/officer/tickets/{gid}/review', headers=self.headers,
                                    json={'action':'override_category','category_id':'ELECTRICITY'})
        self.assertEqual(response.status_code, 403)
        with main.db() as conn:
            row = conn.execute('SELECT category_id,department FROM grievances WHERE id=?', (gid,)).fetchone()
        self.assertEqual(row['category_id'], 'WATER')
        self.assertEqual(row['department'], 'Water Department')

    def test_citizen_cannot_access_staff_portal_or_review_action(self):
        citizen_token = 'officer-ops-citizen-token'
        main.AUTH_SESSIONS[citizen_token] = {'role':'citizen','citizen_id':999,'expires':9999999999}
        headers = {'Authorization':'Bearer '+citizen_token}
        try:
            self.assertEqual(self.client.get('/api/officer/portal', headers=headers).status_code, 403)
            with main.db() as conn:
                gid = main.add_grievance(conn, 'Citizen', 'English', 'WATER',
                                         'Water supply stopped in Ward 24', 'Ward 24', 'Medium', seed=True)
            denied = self.client.post(f'/api/officer/tickets/{gid}/review', headers=headers,
                                      json={'action':'approve'})
            self.assertEqual(denied.status_code, 403)
            with main.db() as conn:
                row = conn.execute('SELECT status FROM grievances WHERE id=?', (gid,)).fetchone()
            self.assertEqual(row['status'], 'Assigned')
        finally:
            main.AUTH_SESSIONS.pop(citizen_token, None)

    def test_officer_portal_masks_sensitive_identity_and_limits_department(self):
        with main.db() as conn:
            protected_gid = main.add_grievance(conn, 'Protected Person', 'English', 'SAFETY',
                                               'Safety complaint requiring privacy', 'Ward 25', 'High', seed=True)
            other_gid = main.add_grievance(conn, 'Other Person', 'English', 'ELECTRICITY',
                                           'Street lights failed in Ward 26', 'Ward 26', 'Medium', seed=True)
        response = self.client.get('/api/officer/portal', headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        ids = [ticket['id'] for group in response.json()['roots'] for ticket in group['tickets']]
        # A Water officer must not see cases routed to the Grievance Redressal Officer.
        self.assertNotIn(protected_gid, ids)
        self.assertNotIn(other_gid, ids)
        supervisor_response = self.client.get('/api/officer/portal', headers=self.supervisor_headers)
        self.assertEqual(supervisor_response.status_code, 200, supervisor_response.text)
        supervisor_tickets = [ticket for group in supervisor_response.json()['roots'] for ticket in group['tickets']]
        protected = next(ticket for ticket in supervisor_tickets if ticket['id'] == protected_gid)
        self.assertNotEqual(protected['name'], 'Protected Person')



if __name__ == '__main__':
    unittest.main()
