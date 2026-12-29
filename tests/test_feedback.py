import unittest
import sqlite3
import json
import tempfile
import os
from feedback import FeedbackInbox


class TestFeedbackInbox(unittest.TestCase):
    
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        self.temp_db.close()
        self.inbox = FeedbackInbox(self.temp_db.name)
    
    def tearDown(self):
        self.inbox.close()
        if os.path.exists(self.temp_db.name):
            os.unlink(self.temp_db.name)
        if os.path.exists(self.temp_db.name + '-wal'):
            os.unlink(self.temp_db.name + '-wal')
        if os.path.exists(self.temp_db.name + '-shm'):
            os.unlink(self.temp_db.name + '-shm')
    
    def test_submit_valid(self):
        row_id = self.inbox.submit(
            agent_id='agent_1',
            tool_name='tool_a',
            metric_json='{"score": 95}',
            message='Good feedback'
        )
        self.assertIsInstance(row_id, int)
        self.assertGreater(row_id, 0)
    
    def test_list_recent_valid(self):
        self.inbox.submit('agent_1', 'tool_a', '{"score": 85}', 'First')
        self.inbox.submit('agent_2', 'tool_b', '{"score": 90}', 'Second')
        rows = self.inbox.list_recent(n=10)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['message'], 'Second')
    
    def test_message_exceeds_1000_chars(self):
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent_1',
                tool_name='tool_a',
                metric_json='{"score": 90}',
                message='x' * 1001
            )
        self.assertIn('message must be <= 1000 chars', str(ctx.exception))
    
    def test_injection_sql_comment_dash(self):
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent--1',
                tool_name='tool_a',
                metric_json='{"score": 90}',
                message='test'
            )
        self.assertEqual(str(ctx.exception), 'SAFE_HALT')
    
    def test_injection_semicolon(self):
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent_1',
                tool_name='tool;drop',
                metric_json='{"score": 90}',
                message='test'
            )
        self.assertEqual(str(ctx.exception), 'SAFE_HALT')
    
    def test_injection_script_tag(self):
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent_1',
                tool_name='tool_a',
                metric_json='{"score": 90}',
                message='<script>alert(1)</script>'
            )
        self.assertEqual(str(ctx.exception), 'SAFE_HALT')


if __name__ == '__main__':
    unittest.main()
