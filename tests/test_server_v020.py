import json
import os
import sqlite3
import sys
import tempfile
import unittest


class TestServerV020(unittest.TestCase):
    """Unit tests for aimesh-mcp v0.2.0 feedback_submit and feedback_list MCP calls."""

    def setUp(self):
        """Set up test fixtures with temporary database."""
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, 'test_feedback.db')
        src_path = os.path.join(os.path.dirname(__file__), '..', 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)
        # Provide a stub store module so server.py can import without error
        import types
        if 'aimesh_mcp' not in sys.modules:
            pkg = types.ModuleType('aimesh_mcp')
            pkg.__path__ = [os.path.join(src_path, 'aimesh_mcp')]
            pkg.__package__ = 'aimesh_mcp'
            sys.modules['aimesh_mcp'] = pkg
        if 'aimesh_mcp.store' not in sys.modules:
            store_mod = types.ModuleType('aimesh_mcp.store')
            class Store:
                def __init__(self, data_dir): pass
            store_mod.Store = Store
            sys.modules['aimesh_mcp.store'] = store_mod
            sys.modules['aimesh_mcp'].store = store_mod
        from aimesh_mcp.server import FeedbackInbox
        self.FeedbackInbox = FeedbackInbox
        self.inbox = FeedbackInbox(db_path=self.db_path)

    def tearDown(self):
        """Clean up temporary database."""
        self.inbox.close()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        for f in os.listdir(self.temp_dir):
            os.remove(os.path.join(self.temp_dir, f))
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def test_feedback_submit_valid(self):
        """Test successful feedback submission with valid inputs."""
        row_id = self.inbox.submit(
            agent_id='agent_001',
            tool_name='search',
            metric_json='{"latency": 1500, "accuracy": 95}',
            message='Fast and accurate search'
        )
        self.assertIsInstance(row_id, int)
        self.assertGreater(row_id, 0)

    def test_feedback_list_retrieves_recent(self):
        """Test feedback_list returns recently submitted entries."""
        self.inbox.submit('agent_1', 'tool_1', '{"score": 100}', 'msg1')
        self.inbox.submit('agent_2', 'tool_2', '{"score": 95}', 'msg2')
        results = self.inbox.list_recent(n=10)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['agent_id'], 'agent_2')
        self.assertEqual(results[0]['message'], 'msg2')
        self.assertEqual(results[1]['agent_id'], 'agent_1')

    def test_feedback_submit_injection_safe_halt(self):
        """Test that SQL injection attempts trigger SAFE_HALT."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent_001',
                tool_name='tool--DROP',
                metric_json='{}',
                message='msg'
            )
        self.assertEqual(str(ctx.exception), 'SAFE_HALT')

    def test_feedback_submit_validation_constraints(self):
        """Test feedback submission enforces field length and format constraints."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='',
                tool_name='tool',
                metric_json='{}',
                message='msg'
            )
        self.assertIn('agent_id must be non-empty', str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit(
                agent_id='agent_001',
                tool_name='tool',
                metric_json='{"key": "value"}' * 50,
                message='msg'
            )
        self.assertIn('metric_json must be <= 512 chars', str(ctx.exception))

    def test_feedback_list_limit_parameter(self):
        """Test feedback_list respects the n parameter for limiting results."""
        for i in range(5):
            self.inbox.submit(f'agent_{i}', 'tool', '{}', f'msg_{i}')
        results_all = self.inbox.list_recent(n=10)
        results_limited = self.inbox.list_recent(n=2)
        self.assertEqual(len(results_all), 5)
        self.assertEqual(len(results_limited), 2)
        self.assertEqual(results_limited[0]['agent_id'], 'agent_4')


if __name__ == '__main__':
    unittest.main()
