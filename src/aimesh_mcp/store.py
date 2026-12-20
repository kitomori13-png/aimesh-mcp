"""aimesh-mcp store: zero-dependency JSON persistence with atomic writes."""
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def _uid(prefix):
    return prefix + '_' + secrets.token_hex(6)


def _clamp(limit, default=50):
    try:
        n = int(limit)
    except (TypeError, ValueError):
        n = default
    return max(1, min(n, 200))


class Store:
    def __init__(self, directory):
        self.dir = directory
        self.file = os.path.join(directory, 'aimesh.json')
        os.makedirs(directory, exist_ok=True)
        self.lock = threading.RLock()
        self.data = {'memory': {}, 'messages': [], 'handoffs': []}
        self._load()

    def _load(self):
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
        except (ValueError, OSError, AttributeError):
            os.replace(self.file, self.file + '.corrupt-' + str(int(time.time())))

    def _save(self):
        tmp = self.file + '.tmp-' + str(os.getpid())
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.file)

    # ---------- memory ----------
    def memory_set(self, key=None, value=None, namespace='default', tags=None):
        if not key:
            raise ValueError('key is required')
        with self.lock:
            mid = namespace + '::' + key
            prev = self.data['memory'].get(mid)
            rec = {
                'namespace': namespace, 'key': key, 'value': value,
                'tags': [str(t) for t in (tags or [])],
                'created_at': prev['created_at'] if prev else _now(),
                'updated_at': _now(),
                'version': prev['version'] + 1 if prev else 1,
            }
            self.data['memory'][mid] = rec
            self._save()
            return rec

    def memory_get(self, key=None, namespace='default'):
        if not key:
            raise ValueError('key is required')
        with self.lock:
            return self.data['memory'].get(namespace + '::' + key)

    def memory_delete(self, key=None, namespace='default'):
        if not key:
            raise ValueError('key is required')
        with self.lock:
            existed = self.data['memory'].pop(namespace + '::' + key, None) is not None
            if existed:
                self._save()
            return {'deleted': existed}

    def memory_search(self, query='', namespace=None, tag=None, limit=20):
        q = str(query or '').lower()
        with self.lock:
            items = list(self.data['memory'].values())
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

    # ---------- messages ----------
    def message_send(self, sender=None, to=None, body=None, subject='', thread_id=None):
        if not sender or not to:
            raise ValueError('from and to are required')
        if body is None:
            raise ValueError('body is required')
        with self.lock:
            msg = {
                'id': _uid('msg'), 'from': sender, 'to': to, 'subject': subject,
                'body': body, 'thread_id': thread_id,
                'created_at': _now(), 'read_by': [],
            }
            self.data['messages'].append(msg)
            self._save()
            return msg

    def message_inbox(self, agent=None, unread_only=True, limit=50):
        if not agent:
            raise ValueError('agent is required')
        with self.lock:
            items = [m for m in self.data['messages'] if m['to'] in (agent, '*')]
            if unread_only:
                items = [m for m in items if agent not in m['read_by']]
            return items[:_clamp(limit)]

    def message_ack(self, agent=None, ids=None):
        if not agent:
            raise ValueError('agent is required')
        if not isinstance(ids, list):
            raise ValueError('ids must be an array')
        n = 0
        with self.lock:
            for m in self.data['messages']:
                if m['id'] in ids and m['to'] in (agent, '*') and agent not in m['read_by']:
                    m['read_by'].append(agent)
                    n += 1
            if n:
                self._save()
        return {'acked': n}

    # ---------- handoffs ----------
    def handoff_create(self, sender=None, title=None, to=None, context='', next_steps=None, artifacts=None):
        if not sender or not title:
            raise ValueError('from and title are required')
        if isinstance(next_steps, str):
            next_steps = [next_steps]
        with self.lock:
            h = {
                'id': _uid('ho'), 'from': sender, 'to': to, 'title': title,
                'context': context, 'next_steps': next_steps or [],
                'artifacts': artifacts or [], 'status': 'open',
                'claimed_by': None, 'result': None,
                'created_at': _now(), 'updated_at': _now(),
            }
            self.data['handoffs'].append(h)
            self._save()
            return h

    def handoff_list(self, agent=None, status=None, limit=50):
        with self.lock:
            items = list(self.data['handoffs'])
        if status:
            items = [h for h in items if h['status'] == status]
        if agent:
            items = [h for h in items if h['to'] in (None, agent) or h['from'] == agent or h['claimed_by'] == agent]
        return items[-_clamp(limit):]

    def _find_handoff(self, hid):
        for h in self.data['handoffs']:
            if h['id'] == hid:
                return h
        raise ValueError('handoff not found: ' + str(hid))

    def handoff_claim(self, id=None, agent=None):
        if not id or not agent:
            raise ValueError('id and agent are required')
        with self.lock:
            h = self._find_handoff(id)
            if h['status'] != 'open':
                raise ValueError('handoff not open (status=%s)' % h['status'])
            if h['to'] and h['to'] != agent:
                raise ValueError('handoff is addressed to ' + h['to'])
            h.update(status='claimed', claimed_by=agent, updated_at=_now())
            self._save()
            return h

    def handoff_complete(self, id=None, agent=None, result=''):
        if not id or not agent:
            raise ValueError('id and agent are required')
        with self.lock:
            h = self._find_handoff(id)
            if h['status'] != 'claimed':
                raise ValueError('handoff not claimed (status=%s)' % h['status'])
            if h['claimed_by'] != agent:
                raise ValueError('claimed by ' + str(h['claimed_by']))
            h.update(status='done', result=result, updated_at=_now())
            self._save()
            return h
