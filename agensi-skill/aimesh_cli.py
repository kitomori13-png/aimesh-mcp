#!/usr/bin/env python3
"""aimesh-mcp CLI: compact stdlib-only wrapper for all 11 operations."""
import argparse
import json
import os
import sys
import fcntl
from pathlib import Path


def _now():
    """ISO 8601 UTC timestamp."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def _uid(prefix):
    """Generate unique ID."""
    import secrets
    return prefix + '_' + secrets.token_hex(6)


def _clamp(limit, default=50):
    """Clamp limit to [1, 200]."""
    try:
        n = int(limit)
    except (TypeError, ValueError):
        n = default
    return max(1, min(n, 200))


class Store:
    """Atomic JSON store with file locking."""

    def __init__(self, filepath):
        self.file = filepath
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self.data = {'memory': {}, 'messages': [], 'handoffs': []}
        self._load()

    def _load(self):
        """Load from disk."""
        if not os.path.exists(self.file):
            return
        try:
            with open(self.file, 'r', encoding='utf-8') as f:
                raw = json.load(f)
            self.data = {
                'memory': raw.get('memory', {}),
                'messages': raw.get('messages', []),
                'handoffs': raw.get('handoffs', []),
            }
        except (ValueError, OSError):
            pass

    def _save(self):
        """Atomic write with fcntl lock."""
        tmp = self.file + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        os.replace(tmp, self.file)

    def _lock_read(self):
        """Context manager for read lock."""
        class ReadLock:
            def __init__(self, store):
                self.store = store
            def __enter__(self):
                return self.store.data
            def __exit__(self, *args):
                pass
        return ReadLock(self)

    def _lock_write(self):
        """Context manager for write lock."""
        class WriteLock:
            def __init__(self, store):
                self.store = store
            def __enter__(self):
                return self.store.data
            def __exit__(self, *args):
                self.store._save()
        return WriteLock(self)

    # ========== MEMORY ==========
    def memory_set(self, key, value, namespace='default', tags=None):
        """Set memory key."""
        if not key:
            raise ValueError('key required')
        with self._lock_write() as data:
            mid = namespace + '::' + key
            prev = data['memory'].get(mid)
            rec = {
                'namespace': namespace, 'key': key, 'value': value,
                'tags': [str(t) for t in (tags or [])],
                'created_at': prev['created_at'] if prev else _now(),
                'updated_at': _now(),
                'version': prev['version'] + 1 if prev else 1,
            }
            data['memory'][mid] = rec
            return rec

    def memory_get(self, key, namespace='default'):
        """Get memory key."""
        if not key:
            raise ValueError('key required')
        with self._lock_read() as data:
            return data['memory'].get(namespace + '::' + key)

    def memory_delete(self, key, namespace='default'):
        """Delete memory key."""
        if not key:
            raise ValueError('key required')
        with self._lock_write() as data:
            existed = data['memory'].pop(namespace + '::' + key, None) is not None
            return {'deleted': existed}

    def memory_search(self, query='', namespace=None, tag=None, limit=20):
        """Search memory."""
        q = str(query or '').lower()
        with self._lock_read() as data:
            items = list(data['memory'].values())
        if namespace:
            items = [r for r in items if r['namespace'] == namespace]
        if tag:
            items = [r for r in items if tag in r['tags']]
        if q:
            items = [r for r in items if q in (
                r['key'] + ' ' + json.dumps(r['value'], ensure_ascii=False) + ' ' + ' '.join(r['tags'])
            ).lower()]
        items.sort(key=lambda r: r['updated_at'], reverse=True)
        return items[:_clamp(limit, 20)]

    # ========== MESSAGES ==========
    def message_send(self, sender, to, body, subject='', thread_id=None):
        """Send message."""
        if not sender or not to or body is None:
            raise ValueError('sender, to, body required')
        with self._lock_write() as data:
            msg = {
                'id': _uid('msg'), 'from': sender, 'to': to, 'subject': subject,
                'body': body, 'thread_id': thread_id,
                'created_at': _now(), 'read_by': [],
            }
            data['messages'].append(msg)
            return msg

    def message_inbox(self, agent, unread_only=True, limit=50):
        """Get inbox."""
        if not agent:
            raise ValueError('agent required')
        with self._lock_read() as data:
            items = [m for m in data['messages'] if m['to'] in (agent, '*')]
            if unread_only:
                items = [m for m in items if agent not in m['read_by']]
            return items[:_clamp(limit)]

    def message_ack(self, agent, ids):
        """Acknowledge messages."""
        if not agent or not isinstance(ids, list):
            raise ValueError('agent and ids (list) required')
        n = 0
        with self._lock_write() as data:
            for m in data['messages']:
                if m['id'] in ids and m['to'] in (agent, '*') and agent not in m['read_by']:
                    m['read_by'].append(agent)
                    n += 1
        return {'acked': n}

    # ========== HANDOFFS ==========
    def handoff_create(self, sender, title, to=None, context='', next_steps=None, artifacts=None):
        """Create handoff."""
        if not sender or not title:
            raise ValueError('sender and title required')
        if isinstance(next_steps, str):
            next_steps = [next_steps]
        with self._lock_write() as data:
            h = {
                'id': _uid('ho'), 'from': sender, 'to': to, 'title': title,
                'context': context, 'next_steps': next_steps or [],
                'artifacts': artifacts or [], 'status': 'open',
                'claimed_by': None, 'result': None,
                'created_at': _now(), 'updated_at': _now(),
            }
            data['handoffs'].append(h)
            return h

    def handoff_list(self, agent=None, status=None, limit=50):
        """List handoffs."""
        with self._lock_read() as data:
            items = list(data['handoffs'])
        if status:
            items = [h for h in items if h['status'] == status]
        if agent:
            items = [h for h in items if h['to'] in (None, agent) or h['from'] == agent or h['claimed_by'] == agent]
        return items[-_clamp(limit):]

    def handoff_claim(self, hid, agent):
        """Claim handoff."""
        if not hid or not agent:
            raise ValueError('id and agent required')
        with self._lock_write() as data:
            h = None
            for x in data['handoffs']:
                if x['id'] == hid:
                    h = x
                    break
            if not h:
                raise ValueError('handoff not found')
            if h['status'] != 'open':
                raise ValueError('handoff not open')
            if h['to'] and h['to'] != agent:
                raise ValueError('handoff addressed to ' + h['to'])
            h.update(status='claimed', claimed_by=agent, updated_at=_now())
            return h

    def handoff_complete(self, hid, agent, result=''):
        """Complete handoff."""
        if not hid or not agent:
            raise ValueError('id and agent required')
        with self._lock_write() as data:
            h = None
            for x in data['handoffs']:
                if x['id'] == hid:
                    h = x
                    break
            if not h:
                raise ValueError('handoff not found')
            if h['status'] != 'claimed':
                raise ValueError('handoff not claimed')
            if h['claimed_by'] != agent:
                raise ValueError('claimed by ' + str(h['claimed_by']))
            h.update(status='done', result=result, updated_at=_now())
            return h


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description='aimesh-mcp CLI')
    parser.add_argument('--store', default=os.path.expanduser('~/.aimesh-mcp/aimesh.json'),
                        help='Store file path')
    subparsers = parser.add_subparsers(dest='cmd', required=True)

    # memory_set
    p = subparsers.add_parser('memory_set')
    p.add_argument('--key', required=True)
    p.add_argument('--value', required=True)
    p.add_argument('--namespace', default='default')
    p.add_argument('--tags', nargs='*', default=[])

    # memory_get
    p = subparsers.add_parser('memory_get')
    p.add_argument('--key', required=True)
    p.add_argument('--namespace', default='default')

    # memory_delete
    p = subparsers.add_parser('memory_delete')
    p.add_argument('--key', required=True)
    p.add_argument('--namespace', default='default')

    # memory_search
    p = subparsers.add_parser('memory_search')
    p.add_argument('--query', default='')
    p.add_argument('--namespace')
    p.add_argument('--tag')
    p.add_argument('--limit', default=20)

    # message_send
    p = subparsers.add_parser('message_send')
    p.add_argument('--sender', required=True)
    p.add_argument('--to', required=True)
    p.add_argument('--body', required=True)
    p.add_argument('--subject', default='')
    p.add_argument('--thread_id')

    # message_inbox
    p = subparsers.add_parser('message_inbox')
    p.add_argument('--agent', required=True)
    p.add_argument('--unread_only', action='store_true', default=True)
    p.add_argument('--limit', default=50)

    # message_ack
    p = subparsers.add_parser('message_ack')
    p.add_argument('--agent', required=True)
    p.add_argument('--ids', nargs='+', required=True)

    # handoff_create
    p = subparsers.add_parser('handoff_create')
    p.add_argument('--sender', required=True)
    p.add_argument('--title', required=True)
    p.add_argument('--to')
    p.add_argument('--context', default='')
    p.add_argument('--next_steps', nargs='*')
    p.add_argument('--artifacts', nargs='*')

    # handoff_list
    p = subparsers.add_parser('handoff_list')
    p.add_argument('--agent')
    p.add_argument('--status')
    p.add_argument('--limit', default=50)

    # handoff_claim
    p = subparsers.add_parser('handoff_claim')
    p.add_argument('--id', required=True)
    p.add_argument('--agent', required=True)

    # handoff_complete
    p = subparsers.add_parser('handoff_complete')
    p.add_argument('--id', required=True)
    p.add_argument('--agent', required=True)
    p.add_argument('--result', default='')

    args = parser.parse_args()
    store = Store(args.store)

    try:
        if args.cmd == 'memory_set':
            result = store.memory_set(args.key, args.value, args.namespace, args.tags)
        elif args.cmd == 'memory_get':
            result = store.memory_get(args.key, args.namespace)
        elif args.cmd == 'memory_delete':
            result = store.memory_delete(args.key, args.namespace)
        elif args.cmd == 'memory_search':
            result = store.memory_search(args.query, args.namespace, args.tag, args.limit)
        elif args.cmd == 'message_send':
            result = store.message_send(args.sender, args.to, args.body, args.subject, args.thread_id)
        elif args.cmd == 'message_inbox':
            result = store.message_inbox(args.agent, args.unread_only, args.limit)
        elif args.cmd == 'message_ack':
            result = store.message_ack(args.agent, args.ids)
        elif args.cmd == 'handoff_create':
            result = store.handoff_create(args.sender, args.title, args.to, args.context, args.next_steps, args.artifacts)
        elif args.cmd == 'handoff_list':
            result = store.handoff_list(args.agent, args.status, args.limit)
        elif args.cmd == 'handoff_claim':
            result = store.handoff_claim(args.id, args.agent)
        elif args.cmd == 'handoff_complete':
            result = store.handoff_complete(args.id, args.agent, args.result)
        else:
            result = {'error': 'unknown command'}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(json.dumps({'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
