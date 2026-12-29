"""
AIMesh MCP v0.2.0 Feedback Persistence Layer
Stdlib-only SQLite3 with WAL journaling and SAFE_HALT injection blocking.
"""

import sqlite3
import json
import re
import time
from typing import Optional


class FeedbackInbox:
    """SQLite3-backed feedback store with WAL mode and injection safety."""

    # Injection pattern: SQL keywords, comments, stored procedures
    INJECTION_PATTERN = re.compile(
        r"(--|;|/\*|\*/|xp_|UNION|DROP|INSERT|SELECT|DELETE|UPDATE)",
        re.IGNORECASE
    )

    # Agent ID: alphanumeric, hyphen, underscore; max 64 chars
    AGENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

    # Tool name: alphanumeric, dot, hyphen, underscore; max 128 chars
    TOOL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")

    def __init__(self, db_path: str = ":memory:"):
        """
        Initialize FeedbackInbox with SQLite3 WAL mode.

        Args:
            db_path: Path to SQLite database file or ":memory:" for in-memory DB.
        """
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

        # Enable WAL mode for concurrent read/write safety
        self.conn.execute("PRAGMA journal_mode=WAL")

        # Create feedback table if not exists
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY,
                agent_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                metric_json TEXT,
                message TEXT,
                ts REAL NOT NULL
            )
            """
        )
        self.conn.commit()

    def _validate_field(
        self, field_name: str, value: str, max_len: int, pattern: Optional[re.Pattern] = None
    ) -> None:
        """
        Validate a string field for injection and format.

        Args:
            field_name: Name of field (for error messages).
            value: Value to validate.
            max_len: Maximum allowed length.
            pattern: Optional regex pattern for allowed format.

        Raises:
            ValueError: If validation fails (SAFE_HALT).
        """
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be string")

        if len(value) == 0:
            raise ValueError(f"{field_name} cannot be empty")

        if len(value) > max_len:
            raise ValueError(f"{field_name} exceeds max length {max_len}")

        if self.INJECTION_PATTERN.search(value):
            raise ValueError(f"{field_name} contains forbidden SQL/injection patterns")

        if pattern and not pattern.match(value):
            raise ValueError(f"{field_name} format invalid: {value}")

    def submit(
        self,
        agent_id: str,
        tool_name: str,
        metric_json: str,
        message: str = ""
    ) -> int:
        """
        Submit feedback entry with strict validation.

        Args:
            agent_id: Agent identifier [A-Za-z0-9_-], max 64 chars.
            tool_name: Tool name [A-Za-z0-9_.-], max 128 chars.
            metric_json: JSON-formatted metrics, max 4096 chars.
            message: Optional feedback message, max 1000 chars.

        Returns:
            Inserted row ID (lastrowid).

        Raises:
            ValueError: If any validation fails (SAFE_HALT).
        """
        # Validate agent_id
        self._validate_field("agent_id", agent_id, 64, self.AGENT_ID_PATTERN)

        # Validate tool_name
        self._validate_field("tool_name", tool_name, 128, self.TOOL_NAME_PATTERN)

        # Validate metric_json
        if metric_json:
            self._validate_field("metric_json", metric_json, 4096)
            try:
                json.loads(metric_json)
            except json.JSONDecodeError as e:
                raise ValueError(f"metric_json invalid JSON: {e}")
        else:
            metric_json = None

        # Validate message
        if message:
            if len(message) > 1000:
                raise ValueError("message exceeds max length 1000")
            if self.INJECTION_PATTERN.search(message):
                raise ValueError("message contains forbidden SQL/injection patterns")
        else:
            message = None

        # Insert row
        ts = time.time()
        cursor = self.conn.execute(
            """
            INSERT INTO feedback (agent_id, tool_name, metric_json, message, ts)
            VALUES (?, ?, ?, ?, ?)
            """,
            (agent_id, tool_name, metric_json, message, ts)
        )
        self.conn.commit()

        return cursor.lastrowid

    def list_recent(self, n: int = 20) -> list:
        """
        Retrieve most recent feedback entries.

        Args:
            n: Number of recent entries to return (default 20).

        Returns:
            List of dicts with keys: id, agent_id, tool_name, metric_json, message, ts.
        """
        cursor = self.conn.execute(
            """
            SELECT id, agent_id, tool_name, metric_json, message, ts
            FROM feedback
            ORDER BY ts DESC
            LIMIT ?
            """,
            (n,)
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        """Close database connection."""
        self.conn.close()
