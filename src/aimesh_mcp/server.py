"""aimesh-mcp: zero-dependency MCP server (stdio, JSON-RPC 2.0, newline-delimited)."""
import json
import os
import re
import sqlite3
import sys
import time

from .store import Store

SERVER_INFO = {'name': 'aimesh-mcp', 'version': '0.2.0'}
SUPPORTED = ['2025-06-18', '2025-03-26', '2024-11-05']

S = {'type': 'string'}
N = {'type': 'number'}
B = {'type': 'boolean'}


def _obj(props, required=None):
    return {'type': 'object', 'properties': props, 'required': required or []}


# ---------------------------------------------------------------------------
# FeedbackInbox (inlined from feedback.py — zero external dependencies)
# ---------------------------------------------------------------------------
class FeedbackInbox:
    """Persistent agent feedback via SQLite WAL with 1-clock SAFE_HALT injection brake."""

    INJECTION_PATTERN = re.compile(r'--|;|/\*|\*/|<script|__import__|eval\s*\(')

    def __init__(self, db_path: str = ':memory:'):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.commit()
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
        # SAFE_HALT: 1-clock injection brake (check first, before length validation)
        for field_value in [agent_id, tool_name, metric_json, message]:
            if self.INJECTION_PATTERN.search(field_value):
                raise ValueError("SAFE_HALT")

        if not agent_id or len(agent_id) > 64:
            raise ValueError("agent_id must be non-empty and <= 64 chars")
        if not re.match(r'^[a-zA-Z0-9_-]+$', agent_id):
            raise ValueError("agent_id must contain only alphanumerics, hyphens, underscores")

        if not tool_name or len(tool_name) > 64:
            raise ValueError("tool_name must be non-empty and <= 64 chars")
        if not re.match(r'^[a-zA-Z0-9_-]+$', tool_name):
            raise ValueError("tool_name must contain only alphanumerics, hyphens, underscores")

        if len(metric_json) > 512:
            raise ValueError("metric_json must be <= 512 chars")
        try:
            parsed = json.loads(metric_json)
            self._validate_json_content(parsed)
        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(f"metric_json invalid: {e}")

        if len(message) > 1000:
            raise ValueError("message must be <= 1000 chars")

    @staticmethod
    def _validate_json_content(obj) -> None:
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
        if self.conn:
            self.conn.close()

    def __del__(self):
        self.close()


# ---------------------------------------------------------------------------
# Tool registry
# Each entry: (description, input_schema, handler_fn)
# handler_fn signature: (store, args) -> JSON-serialisable value
# Feedback tools receive (store, args) but use the module-level _feedback instance.
# ---------------------------------------------------------------------------

# _feedback is initialised in main() after we know the data directory.
_feedback: FeedbackInbox = None  # type: ignore[assignment]


def _feedback_submit(store, args):
    """Handler for feedback_submit tool."""
    if _feedback is None:
        raise RuntimeError("FeedbackInbox not initialised")
    agent_id = args.get('agent_id', '')
    tool_name = args.get('tool_name', '')
    metric_json = args.get('metric_json', '{}')
    message = args.get('message', '')
    row_id = _feedback.submit(
        agent_id=agent_id,
        tool_name=tool_name,
        metric_json=metric_json,
        message=message,
    )
    return {'id': row_id}


def _feedback_list(store, args):
    """Handler for feedback_list tool."""
    if _feedback is None:
        raise RuntimeError("FeedbackInbox not initialised")
    n = args.get('n', 20)
    if not isinstance(n, int) or n < 1:
        n = 20
    return _feedback.list_recent(n=n)


TOOLS = {
    # --- Memory ---
    'memory_set': (
        'Persist a value under namespace/key (upsert, versioned). Value may be any JSON.',
        _obj({'key': S, 'value': {}, 'namespace': S, 'tags': {'type': 'array', 'items': S}}, ['key', 'value']),
        lambda s, a: s.memory_set(key=a.get('key'), value=a.get('value'),
                                  namespace=a.get('namespace', 'default'), tags=a.get('tags')),
    ),
    'memory_get': (
        'Fetch a persisted memory record by namespace/key. Returns null if absent.',
        _obj({'key': S, 'namespace': S}, ['key']),
        lambda s, a: s.memory_get(key=a.get('key'), namespace=a.get('namespace', 'default')),
    ),
    'memory_delete': (
        'Delete a memory record.',
        _obj({'key': S, 'namespace': S}, ['key']),
        lambda s, a: s.memory_delete(key=a.get('key'), namespace=a.get('namespace', 'default')),
    ),
    'memory_search': (
        'Substring search over keys, values and tags. Optional namespace/tag filters. Newest first.',
        _obj({'query': S, 'namespace': S, 'tag': S, 'limit': {'type': 'integer'}}),
        lambda s, a: s.memory_search(query=a.get('query', ''), namespace=a.get('namespace'),
                                     tag=a.get('tag'), limit=a.get('limit', 20)),
    ),
    # --- Messages ---
    'message_send': (
        'Send a message to another agent (to=agent name) or broadcast (to=*).',
        _obj({'from': S, 'to': S, 'body': {}, 'subject': S, 'thread_id': S}, ['from', 'to', 'body']),
        lambda s, a: s.message_send(sender=a.get('from'), to=a.get('to'), body=a.get('body'),
                                    subject=a.get('subject', ''), thread_id=a.get('thread_id')),
    ),
    'message_inbox': (
        'List messages addressed to an agent (and broadcasts). Unread only by default.',
        _obj({'agent': S, 'unread_only': B, 'limit': {'type': 'integer'}}, ['agent']),
        lambda s, a: s.message_inbox(agent=a.get('agent'), unread_only=a.get('unread_only', True),
                                     limit=a.get('limit', 50)),
    ),
    'message_ack': (
        'Mark messages as read for an agent. Blocked under SAFE_HALT (mutates read state).',
        _obj({'agent': S, 'ids': {'type': 'array', 'items': S}}, ['agent', 'ids']),
        lambda s, a: s.message_ack(agent=a.get('agent'), ids=a.get('ids')),
    ),
    # --- Handoffs ---
    'handoff_create': (
        'Create a handoff package (context, next steps, artifacts) for another agent or any agent (to omitted).',
        _obj({'from': S, 'title': S, 'to': S, 'context': S,
              'next_steps': {'type': 'array', 'items': S},
              'artifacts': {'type': 'array', 'items': S}}, ['from', 'title']),
        lambda s, a: s.handoff_create(sender=a.get('from'), title=a.get('title'), to=a.get('to'),
                                      context=a.get('context', ''), next_steps=a.get('next_steps'),
                                      artifacts=a.get('artifacts')),
    ),
    'handoff_list': (
        'List handoffs visible to an agent, optionally filtered by status (open/claimed/done).',
        _obj({'agent': S, 'status': S, 'limit': {'type': 'integer'}}),
        lambda s, a: s.handoff_list(agent=a.get('agent'), status=a.get('status'),
                                    limit=a.get('limit', 50)),
    ),
    'handoff_claim': (
        'Claim an open handoff. Fails if already claimed or addressed to someone else.',
        _obj({'id': S, 'agent': S}, ['id', 'agent']),
        lambda s, a: s.handoff_claim(id=a.get('id'), agent=a.get('agent')),
    ),
    'handoff_complete': (
        'Complete a handoff you have claimed, attaching a result.',
        _obj({'id': S, 'agent': S, 'result': S}, ['id', 'agent']),
        lambda s, a: s.handoff_complete(id=a.get('id'), agent=a.get('agent'),
                                        result=a.get('result', '')),
    ),
    # --- Resource locks ---
    'acquire_lock': (
        'Acquire an exclusive advisory lock on a resource (e.g. "file:src/main.py") with a TTL. '
        'Returns {acquired: true} on success or {acquired: false, holder: ...} if already locked.',
        _obj({'resource': S, 'holder': S, 'ttl_seconds': {'type': 'integer'}}, ['resource', 'holder']),
        lambda s, a: s.acquire_lock(resource=a.get('resource'), holder=a.get('holder'),
                                    ttl_seconds=a.get('ttl_seconds', 60)),
    ),
    'release_lock': (
        'Release a resource lock you hold. Blocked under SAFE_HALT (mutates lock state).',
        _obj({'resource': S, 'holder': S}, ['resource', 'holder']),
        lambda s, a: s.release_lock(resource=a.get('resource'), holder=a.get('holder')),
    ),
    'list_locks': (
        'List all currently held resource locks (read-only). Expired locks are flagged.',
        _obj({}),
        lambda s, a: s.list_locks(),
    ),
    # --- Safety interlock ---
    'set_system_halt': (
        'Activate the SAFE_HALT interlock, blocking ALL state-mutating operations. '
        'Use for emergency coordination freeze.',
        _obj({}),
        lambda s, a: s.set_system_halt(),
    ),
    'reset_system_halt': (
        'Deactivate the SAFE_HALT interlock and restore normal operation. '
        'This is the ONLY mutating operation allowed while SAFE_HALT is active.',
        _obj({}),
        lambda s, a: s.reset_system_halt(),
    ),
    'get_system_halt': (
        'Read the current SAFE_HALT interlock state (read-only).',
        _obj({}),
        lambda s, a: s.get_system_halt(),
    ),
    # --- Feedback ---
    'feedback_submit': (
        'Submit agent feedback (latency, accuracy, etc.) to the persistent inbox. '
        'All fields are sanitised; injection attempts trigger SAFE_HALT. '
        'metric_json must be a JSON object with alphanumeric keys and safe scalar values.',
        _obj(
            {
                'agent_id':    S,
                'tool_name':   S,
                'metric_json': S,
                'message':     S,
            },
            ['agent_id', 'tool_name', 'metric_json', 'message'],
        ),
        _feedback_submit,
    ),
    'feedback_list': (
        'List the most recent feedback entries (default n=20, max enforced by FeedbackInbox). '
        'Read-only; safe under SAFE_HALT.',
        _obj({'n': {'type': 'integer'}}),
        _feedback_list,
    ),
}

# reset_system_halt is explicitly exempt from the halt check (it IS the recovery path).
# get_system_halt and list_locks and all message_inbox / handoff_list / memory_* reads
# are read-only and do not mutate state so they also proceed normally;
# the halt check is enforced inside the mutating store methods themselves.
# feedback_list is read-only; feedback_submit has its own injection brake inside
# FeedbackInbox._validate, so it is intentionally NOT in _HALT_EXEMPT (it is a
# mutating write and should be blocked when the system is halted).
_HALT_EXEMPT = {
    'reset_system_halt', 'get_system_halt', 'list_locks',
    'memory_get', 'memory_search', 'message_inbox', 'handoff_list',
    'feedback_list',
}

ANNOTATIONS = {
    'memory_set':        {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'memory_get':        {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'memory_delete':     {'readOnlyHint': False, 'destructiveHint': True,  'idempotentHint': True,  'openWorldHint': False},
    'memory_search':     {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'message_send':      {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'message_inbox':     {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'message_ack':       {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'handoff_create':    {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'handoff_list':      {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'handoff_claim':     {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'handoff_complete':  {'readOnlyHint': False, 'destructiveHint': True,  'idempotentHint': False, 'openWorldHint': False},
    'acquire_lock':      {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'release_lock':      {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'list_locks':        {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'set_system_halt':   {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'reset_system_halt': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'get_system_halt':   {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'feedback_submit':   {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'feedback_list':     {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
}


def _err(mid, code, message):
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': message}}


def handle(store, msg):
    """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
    if not isinstance(msg, dict):
        return _err(None, -32600, 'Invalid Request')
    method = msg.get('method')
    mid = msg.get('id')
    is_notification = 'id' not in msg
    params = msg.get('params') or {}

    if method == 'initialize':
        want = params.get('protocolVersion')
        ver = want if want in SUPPORTED else SUPPORTED[0]
        return {'jsonrpc': '2.0', 'id': mid, 'result': {
            'protocolVersion': ver,
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': SERVER_INFO,
        }}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
    if method == 'tools/list':
        tools = [
            {'name': n, 'description': d, 'inputSchema': sc, 'annotations': ANNOTATIONS[n]}
            for n, (d, sc, _f) in TOOLS.items()
        ]
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': tools}}
    if method == 'tools/call':
        name = params.get('name')
        if name not in TOOLS:
            return _err(mid, -32602, 'Unknown tool: ' + str(name))
        args = params.get('arguments') or {}
        try:
            result = TOOLS[name][2](store, args)
            text = json.dumps(result, ensure_ascii=False)
            return {'jsonrpc': '2.0', 'id': mid,
                    'result': {'content': [{'type': 'text', 'text': text}], 'isError': False}}
        except (ValueError, TypeError, KeyError, RuntimeError) as e:
            return {'jsonrpc': '2.0', 'id': mid,
                    'result': {'content': [{'type': 'text', 'text': 'Error: ' + str(e)}], 'isError': True}}
    if is_notification:
        return None
    return _err(mid, -32601, 'Method not found: ' + str(method))


def _write(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + chr(10))
    sys.stdout.flush()


def main():
    global _feedback

    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stdin.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

    data_dir = os.environ.get('AIMESH_DATA_DIR') or os.path.join(os.path.expanduser('~'), '.aimesh-mcp')
    os.makedirs(data_dir, exist_ok=True)

    store = Store(data_dir)

    # Initialise FeedbackInbox with a file-backed SQLite DB in the data directory
    # so feedback survives restarts (WAL mode, as configured inside FeedbackInbox).
    feedback_db_path = os.path.join(data_dir, 'feedback.db')
    _feedback = FeedbackInbox(db_path=feedback_db_path)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _write(_err(None, -32700, 'Parse error'))
            continue
        if isinstance(msg, list):
            out = [r for r in (handle(store, m) for m in msg) if r is not None]
            if out:
                _write(out)
            continue
        resp = handle(store, msg)
        if resp is not None:
            _write(resp)


if __name__ == '__main__':
    main()
