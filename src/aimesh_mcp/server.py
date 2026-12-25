"""aimesh-mcp: zero-dependency MCP server (stdio, JSON-RPC 2.0, newline-delimited)."""
import json
import os
import sys

from .store import Store

SERVER_INFO = {'name': 'aimesh-mcp', 'version': '0.1.1'}
SUPPORTED = ['2025-06-18', '2025-03-26', '2024-11-05']

S = {'type': 'string'}


def _obj(props, required=None):
    return {'type': 'object', 'properties': props, 'required': required or []}


TOOLS = {
    'memory_set': (
        'Persist a value under namespace/key (upsert, versioned). Value may be any JSON.',
        _obj({'key': S, 'value': {}, 'namespace': S, 'tags': {'type': 'array', 'items': S}}, ['key', 'value']),
        lambda s, a: s.memory_set(key=a.get('key'), value=a.get('value'), namespace=a.get('namespace', 'default'), tags=a.get('tags')),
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
        lambda s, a: s.memory_search(query=a.get('query', ''), namespace=a.get('namespace'), tag=a.get('tag'), limit=a.get('limit', 20)),
    ),
    'message_send': (
        'Send a message to another agent (to=agent name) or broadcast (to=*).',
        _obj({'from': S, 'to': S, 'body': {}, 'subject': S, 'thread_id': S}, ['from', 'to', 'body']),
        lambda s, a: s.message_send(sender=a.get('from'), to=a.get('to'), body=a.get('body'), subject=a.get('subject', ''), thread_id=a.get('thread_id')),
    ),
    'message_inbox': (
        'List messages addressed to an agent (and broadcasts). Unread only by default.',
        _obj({'agent': S, 'unread_only': {'type': 'boolean'}, 'limit': {'type': 'integer'}}, ['agent']),
        lambda s, a: s.message_inbox(agent=a.get('agent'), unread_only=a.get('unread_only', True), limit=a.get('limit', 50)),
    ),
    'message_ack': (
        'Mark messages as read for an agent.',
        _obj({'agent': S, 'ids': {'type': 'array', 'items': S}}, ['agent', 'ids']),
        lambda s, a: s.message_ack(agent=a.get('agent'), ids=a.get('ids')),
    ),
    'handoff_create': (
        'Create a handoff package (context, next steps, artifacts) for another agent or any agent (to omitted).',
        _obj({'from': S, 'title': S, 'to': S, 'context': S, 'next_steps': {'type': 'array', 'items': S}, 'artifacts': {'type': 'array', 'items': S}}, ['from', 'title']),
        lambda s, a: s.handoff_create(sender=a.get('from'), title=a.get('title'), to=a.get('to'), context=a.get('context', ''), next_steps=a.get('next_steps'), artifacts=a.get('artifacts')),
    ),
    'handoff_list': (
        'List handoffs visible to an agent, optionally filtered by status (open/claimed/done).',
        _obj({'agent': S, 'status': S, 'limit': {'type': 'integer'}}),
        lambda s, a: s.handoff_list(agent=a.get('agent'), status=a.get('status'), limit=a.get('limit', 50)),
    ),
    'handoff_claim': (
        'Claim an open handoff. Fails if already claimed or addressed to someone else.',
        _obj({'id': S, 'agent': S}, ['id', 'agent']),
        lambda s, a: s.handoff_claim(id=a.get('id'), agent=a.get('agent')),
    ),
    'handoff_complete': (
        'Complete a handoff you have claimed, attaching a result.',
        _obj({'id': S, 'agent': S, 'result': S}, ['id', 'agent']),
        lambda s, a: s.handoff_complete(id=a.get('id'), agent=a.get('agent'), result=a.get('result', '')),
    ),
}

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
}


def _err(mid, code, message):
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': message}}


def handle(store, msg):
    '''Handle one JSON-RPC message. Returns a response dict, or None for notifications.'''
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
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': text}], 'isError': False}}
        except (ValueError, TypeError, KeyError) as e:
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'Error: ' + str(e)}], 'isError': True}}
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
