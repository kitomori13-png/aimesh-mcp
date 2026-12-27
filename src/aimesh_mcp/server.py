"""aimesh-mcp: zero-dependency MCP server (stdio, JSON-RPC 2.0, newline-delimited)."""
import json
import os
import sys

from .store import Store

SERVER_INFO = {'name': 'aimesh-mcp', 'version': '0.1.3'}
SUPPORTED = ['2025-06-18', '2025-03-26', '2024-11-05']

S = {'type': 'string'}
N = {'type': 'number'}
B = {'type': 'boolean'}


def _obj(props, required=None):
    return {'type': 'object', 'properties': props, 'required': required or []}


# ---------------------------------------------------------------------------
# Tool registry
# Each entry: (description, input_schema, handler_fn)
# handler_fn signature: (store, args) -> JSON-serialisable value
# ---------------------------------------------------------------------------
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
}

# reset_system_halt is explicitly exempt from the halt check (it IS the recovery path).
# get_system_halt and list_locks and all message_inbox / handoff_list / memory_* reads
# are read-only and do not mutate state so they also proceed normally;
# the halt check is enforced inside the mutating store methods themselves.
_HALT_EXEMPT = {'reset_system_halt', 'get_system_halt', 'list_locks',
                'memory_get', 'memory_search', 'message_inbox', 'handoff_list'}

ANNOTATIONS = {
    'memory_set':       {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'memory_get':       {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'memory_delete':    {'readOnlyHint': False, 'destructiveHint': True,  'idempotentHint': True,  'openWorldHint': False},
    'memory_search':    {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'message_send':     {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'message_inbox':    {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'message_ack':      {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'handoff_create':   {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'handoff_list':     {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'handoff_claim':    {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'handoff_complete': {'readOnlyHint': False, 'destructiveHint': True,  'idempotentHint': False, 'openWorldHint': False},
    'acquire_lock':     {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False},
    'release_lock':     {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'list_locks':       {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'set_system_halt':  {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'reset_system_halt':{'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
    'get_system_halt':  {'readOnlyHint': True,  'destructiveHint': False, 'idempotentHint': True,  'openWorldHint': False},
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
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stdin.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    data_dir = os.environ.get('AIMESH_DATA_DIR') or os.path.join(os.path.expanduser('~'), '.aimesh-mcp')
    store = Store(data_dir)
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