import sqlite3
import json
import re
import time
from typing import Optional


class FeedbackInbox:
    """Persistent agent feedback via SQLite WAL with 1-clock SAFE_HALT injection brake."""

    # Injection patterns: 1-clock detection on first match
    INJECTION_PATTERN = re.compile(r'--|;|/\*|\*/|<script|__import__|eval\s*\(')

    def __init__(self, db_path: str = ':memory:'):
        """
        Initialize FeedbackInbox.
        
        Args:
            db_path: SQLite database path (default: in-memory)
        
        Raises:
            sqlite3.Error: on database connection failure
        """
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        
        # Enable WAL mode for persistence
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.commit()
        
        # Create feedback table if absent
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                metric_json TEXT NOT NULL,
                message TEXT NOT NULL,
                ts REAL NOT NULL
            )
        ''')
        self.conn.commit()

    def _validate(self, agent_id: str, tool_name: str, metric_json: str, message: str) -> None:
        """
        Validate all fields against constraints.
        
        Args:
            agent_id: agent identifier
            tool_name: tool name
            metric_json: JSON metrics string
            message: feedback message
        
        Raises:
            ValueError: on validation failure or SAFE_HALT trigger
        """
        # SAFE_HALT: 1-clock injection brake (check first, before length validation)
        for field_value in [agent_id, tool_name, metric_json, message]:
            if self.INJECTION_PATTERN.search(field_value):
                raise ValueError("SAFE_HALT")
        
        # agent_id validation
        if not agent_id or len(agent_id) > 64:
            raise ValueError("agent_id must be non-empty and <= 64 chars")
        if not re.match(r'^[a-zA-Z0-9_-]+$', agent_id):
            raise ValueError("agent_id must contain only alphanumerics, hyphens, underscores")
        
        # tool_name validation
        if not tool_name or len(tool_name) > 64:
            raise ValueError("tool_name must be non-empty and <= 64 chars")
        if not re.match(r'^[a-zA-Z0-9_-]+$', tool_name):
            raise ValueError("tool_name must contain only alphanumerics, hyphens, underscores")
        
        # metric_json validation
        if len(metric_json) > 512:
            raise ValueError("metric_json must be <= 512 chars")
        try:
            parsed = json.loads(metric_json)
            # Ensure keys and values are alphanumeric only
            self._validate_json_content(parsed)
        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"metric_json invalid: {e}")
        
        # message validation
        if len(message) > 1000:
            raise ValueError("message must be <= 1000 chars")

    @staticmethod
    def _validate_json_content(obj) -> None:
        """
        Recursively validate JSON keys and values are alphanumeric only.
        
        Args:
            obj: JSON-parsed object
        
        Raises:
            ValueError: if non-alphanumeric content found
        """
        if isinstance(obj, dict):
            for key, value in obj.items():
                if not isinstance(key, str) or not re.match(r'^[a-zA-Z0-9_]+$', key):
                    raise ValueError("JSON keys must be alphanumeric with underscores only")
                FeedbackInbox._validate_json_content(value)
        elif isinstance(obj, list):
            for item in obj:
                FeedbackInbox._validate_json_content(item)
        elif isinstance(obj, str):
            if not re.match(r'^[a-zA-Z0-9_-]*$', obj):
                raise ValueError("JSON string values must be alphanumeric with hyphens/underscores only")
        elif not isinstance(obj, (int, float, bool, type(None))):
            raise ValueError("JSON contains unsupported type")

    def submit(self, agent_id: str, tool_name: str, metric_json: str, message: str) -> int:
        """
        Submit feedback entry.
        
        Args:
            agent_id: agent identifier
            tool_name: tool name
            metric_json: JSON metrics string
            message: feedback message
        
        Returns:
            Row ID of inserted feedback entry
        
        Raises:
            ValueError: on validation failure or SAFE_HALT trigger
        """
        self._validate(agent_id, tool_name, metric_json, message)
        
        ts = time.time()
        cursor = self.conn.execute(
            '''
            INSERT INTO feedback (agent_id, tool_name, metric_json, message, ts)
            VALUES (?, ?, ?, ?, ?)
            ''',
            (agent_id, tool_name, metric_json, message, ts)
        )
        self.conn.commit()
        return cursor.lastrowid

    def list_recent(self, n: int = 20) -> list:
        """
        Retrieve recent feedback entries.
        
        Args:
            n: number of recent entries to return (default: 20)
        
        Returns:
            List of feedback dicts ordered by ts DESC
        """
        cursor = self.conn.execute(
            '''
            SELECT id, agent_id, tool_name, metric_json, message, ts
            FROM feedback
            ORDER BY ts DESC
            LIMIT ?
            ''',
            (n,)
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()

    def __del__(self):
        """Ensure connection is closed on garbage collection."""
        self.close()
