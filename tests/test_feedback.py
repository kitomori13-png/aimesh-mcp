"""
tests/test_feedback.py - AIMesh Feedback Persistence Layer Unit Tests
Stdlib-only unittest for FeedbackInbox with SAFE_HALT injection blocking.
"""

import unittest
import json
import tempfile
import os
from feedback import FeedbackInbox


class TestFeedbackInbox(unittest.TestCase):
    """Unit tests for FeedbackInbox SQLite3 feedback store."""

    def setUp(self):
        """Create in-memory test database."""
        self.inbox = FeedbackInbox(db_path=":memory:")

    def tearDown(self):
        """Close database connection."""
        self.inbox.close()

    def test_submit_valid_feedback(self):
        """Test valid feedback submission."""
        metric_json = json.dumps({"accuracy": 0.95, "latency_ms": 42})
        row_id = self.inbox.submit(
            agent_id="agent-001",
            tool_name="inference.v2",
            metric_json=metric_json,
            message="Performance nominal"
        )
        self.assertIsInstance(row_id, int)
        self.assertGreater(row_id, 0)

    def test_submit_no_message(self):
        """Test feedback submission without optional message."""
        metric_json = json.dumps({"score": 0.87})
        row_id = self.inbox.submit(
            agent_id="bot_alpha",
            tool_name="calc-tool",
            metric_json=metric_json
        )
        self.assertGreater(row_id, 0)

    def test_submit_no_metrics(self):
        """Test feedback submission without metrics."""
        row_id = self.inbox.submit(
            agent_id="agent_beta-1",
            tool_name="debug.log",
            metric_json="",
            message="Status OK"
        )
        self.assertGreater(row_id, 0)

    def test_list_recent_default(self):
        """Test retrieving recent feedback entries."""
        self.inbox.submit("a1", "tool1", json.dumps({"x": 1}), "msg1")
        self.inbox.submit("a2", "tool2", json.dumps({"y": 2}), "msg2")
        results = self.inbox.list_recent(n=10)
        self.assertEqual(len(results), 2)
        self.assertIn("id", results[0])
        self.assertIn("agent_id", results[0])
        self.assertIn("ts", results[0])

    def test_list_recent_limit(self):
        """Test limit parameter on list_recent."""
        for i in range(5):
            self.inbox.submit(f"agent_{i}", f"tool_{i}", "{}", "")
        results = self.inbox.list_recent(n=2)
        self.assertEqual(len(results), 2)

    def test_message_exceeds_1000_chars(self):
        """Test ValueError when message exceeds 1000 chars (SAFE_HALT)."""
        long_msg = "x" * 1001
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent1", "tool1", "{}", long_msg)
        self.assertIn("exceeds max length 1000", str(ctx.exception))

    def test_injection_pattern_union_blocked(self):
        """Test SAFE_HALT blocks UNION SQL injection in agent_id."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent UNION SELECT", "tool1", "{}", "")
        self.assertIn("forbidden SQL/injection patterns", str(ctx.exception))

    def test_injection_pattern_comment_blocked(self):
        """Test SAFE_HALT blocks -- comment injection in tool_name."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent1", "tool--comment", "{}", "")
        self.assertIn("forbidden SQL/injection patterns", str(ctx.exception))

    def test_injection_pattern_message_blocked(self):
        """Test SAFE_HALT blocks injection patterns in message field."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent1", "tool1", "{}", "msg; DROP TABLE")
        self.assertIn("forbidden SQL/injection patterns", str(ctx.exception))

    def test_invalid_json_metric(self):
        """Test ValueError for malformed JSON in metric_json."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent1", "tool1", "{invalid json}", "")
        self.assertIn("invalid JSON", str(ctx.exception))

    def test_agent_id_format_invalid(self):
        """Test ValueError for invalid agent_id format."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("agent@invalid", "tool1", "{}", "")
        self.assertIn("format invalid", str(ctx.exception))

    def test_tool_name_format_valid_with_dots(self):
        """Test valid tool_name with dots."""
        row_id = self.inbox.submit("agent1", "pkg.tool.name", "{}", "")
        self.assertGreater(row_id, 0)

    def test_agent_id_empty_string(self):
        """Test ValueError for empty agent_id."""
        with self.assertRaises(ValueError) as ctx:
            self.inbox.submit("", "tool1", "{}", "")
        self.assertIn("cannot be empty", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
