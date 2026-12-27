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
        # Single reentrant lock guards ALL in-process state mutations.
        # Every read-then-write operation acquires this lock before the first
        # read and holds it through the write, eliminating TOCTOU races that
        # would exist if the read and write were separate critical sections.
        self.lock = threading.RLock()
        self.data = {
            'memory': {},
            'messages': [],
            'handoffs': [],
            'resource_locks': {},   # resource_id -> {holder, expires_at}
        }
        # SAFE_HALT flag: when True, all state-mutating operations are blocked.
        # Only reset_system_halt (and pure reads) may proceed.
        self._halt = False
        self._load()

    # ------------------------------------------------------------------
    # SAFE_HALT helpers
    # ------------------------------------------------------------------

    def _check_halt(self):
        """Raise RuntimeError if the system halt interlock is active."""
        if self._halt:
            raise RuntimeError(
                'SAFE_HALT is active: all mutating operations are blocked. '
                'Call reset_system_halt to restore normal operation.'
            )

    def set_system_halt(self):
        """Activate the SAFE_HALT interlock."""
        with self.lock:
            self._halt = True
        return {'safe_halt': True}

    def reset_system_halt(self):
        """Deactivate the SAFE_HALT interlock (administrative recovery only)."""
        with self.lock:
            self._halt = False
        return {'safe_halt': False}

    def get_system_halt(self):
        return {'safe_halt': self._halt}

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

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
                'resource_locks': raw.get('resource_locks', {}),
            }
        except (ValueError, OSError, AttributeError):
            os.replace(self.file, self.file + '.corrupt-' + str(int(time.time())))

    def _save(self):
        """Atomic file replace: write to tmp then os.replace (rename) so
        readers never see a partial file."""
        tmp = self.file + '.tmp-' + str(os.getpid())
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.file)

    # ------------------------------------------------------------------
    # Memory
    # ------------------------------------------------------------------

    def memory_set(self, key=None, value=None, namespace='default', tags=None):
        if not key:
            raise ValueError('key is required')
        with self.lock:
            self._check_halt()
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
            self._check_halt()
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

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    def message_send(self, sender=None, to=None, body=None, subject='', thread_id=None):
        if not sender or not to:
            raise ValueError('from and to are required')
        if body is None:
            raise ValueError('body is required')
        with self.lock:
            self._check_halt()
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
        """Mark messages as read. Mutates read_by state; blocked under SAFE_HALT."""
        if not agent:
            raise ValueError('agent is required')
        if not isinstance(ids, list):
            raise ValueError('ids must be an array')
        with self.lock:
            # SAFE_HALT blocks this because it mutates read_by state.
            self._check_halt()
            n = 0
            for m in self.data['messages']:
                if m['id'] in ids and m['to'] in (agent, '*') and agent not in m['read_by']:
                    m['read_by'].append(agent)
                    n += 1
            if n:
                self._save()
        return {'acked': n}

    # ------------------------------------------------------------------
    # Handoffs
    # ------------------------------------------------------------------

    def handoff_create(self, sender=None, title=None, to=None, context='', next_steps=None, artifacts=None):
        if not sender or not title:
            raise ValueError('from and title are required')
        if isinstance(next_steps, str):
            next_steps = [next_steps]
        with self.lock:
            self._check_halt()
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
            self._check_halt()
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
            self._check_halt()
            h = self._find_handoff(id)
            if h['status'] != 'claimed':
                raise ValueError('handoff not claimed (status=%s)' % h['status'])
            if h['claimed_by'] != agent:
                raise ValueError('claimed by ' + str(h['claimed_by']))
            h.update(status='done', result=result, updated_at=_now())
            self._save()
            return h

    # ------------------------------------------------------------------
    # Resource locks (advisory, TTL-based)
    # ------------------------------------------------------------------

    def acquire_lock(self, resource=None, holder=None, ttl_seconds=60):
        """Atomically acquire an advisory lock on a resource.

        The entire check-then-set is performed inside a single lock acquisition
        so no two callers can both pass the 'is it free?' check concurrently
        (eliminating the SELECT-before-INSERT TOCTOU race).
        """
        if not resource or not holder:
            raise ValueError('resource and holder are required')
        try:
            ttl = int(ttl_seconds)
        except (TypeError, ValueError):
            ttl = 60
        ttl = max(1, min(ttl, 3600))

        with self.lock:
            self._check_halt()
            now_ts = time.time()
            existing = self.data['resource_locks'].get(resource)
            if existing:
                # Allow re-acquisition by the same holder, or if TTL has expired.
                if existing['holder'] != holder and existing['expires_at'] > now_ts:
                    return {
                        'acquired': False,
                        'resource': resource,
                        'holder': existing['holder'],
                        'expires_at': existing['expires_at'],
                    }
            # Acquire (or renew).
            expires_at = now_ts + ttl
            self.data['resource_locks'][resource] = {
                'holder': holder,
                'acquired_at': now_ts,
                'expires_at': expires_at,
                'ttl_seconds': ttl,
            }
            self._save()
            return {
                'acquired': True,
                'resource': resource,
                'holder': holder,
                'expires_at': expires_at,
            }

    def release_lock(self, resource=None, holder=None):
        """Release a resource lock. Blocked under SAFE_HALT because it mutates
        lock state (another agent relying on the lock must not see it
        disappear while the system is halted for safety review)."""
        if not resource or not holder:
            raise ValueError('resource and holder are required')
        with self.lock:
            self._check_halt()
            existing = self.data['resource_locks'].get(resource)
            if not existing:
                return {'released': False, 'reason': 'lock not held'}
            if existing['holder'] != holder:
                return {'released': False, 'reason': 'not the lock holder'}
            del self.data['resource_locks'][resource]
            self._save()
            return {'released': True, 'resource': resource}

    def list_locks(self):
        """Read-only view of current resource locks (expired locks shown as expired)."""
        with self.lock:
            now_ts = time.time()
            return [
                {
                    'resource': r,
                    'holder': v['holder'],
                    'expires_at': v['expires_at'],
                    'expired': v['expires_at'] <= now_ts,
                }
                for r, v in self.data['resource_locks'].items()
            ]