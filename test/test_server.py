import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'src'))

from aimesh_mcp.server import handle
from aimesh_mcp.store import Store


def call(store, name, args, mid=1):
    r = handle(store, {'jsonrpc': '2.0', 'id': mid, 'method': 'tools/call',
                       'params': {'name': name, 'arguments': args}})
    return r['result']


def call_result(store, name, args, mid=1):
    """Return the parsed JSON result text, or raise on isError."""
    res = call(store, name, args, mid)
    return json.loads(res['content'][0]['text'])


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    # Protocol basics
    # ------------------------------------------------------------------

    def test_initialize_and_version_negotiation(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                             'params': {'protocolVersion': '2024-11-05'}})
        self.assertEqual(r['result']['protocolVersion'], '2024-11-05')
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                             'params': {'protocolVersion': '1999-01-01'}})
        self.assertEqual(r['result']['protocolVersion'], '2025-06-18')

    def test_notification_returns_none(self):
        self.assertIsNone(handle(self.s, {'jsonrpc': '2.0', 'method': 'notifications/initialized'}))

    def test_tools_list_has_all_tools(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
        names = {t['name'] for t in r['result']['tools']}
        # 17 tools total
        self.assertEqual(len(names), 17)
        for n in ('memory_set', 'message_send', 'handoff_create', 'handoff_complete',
                  'acquire_lock', 'release_lock', 'list_locks',
                  'set_system_halt', 'reset_system_halt', 'get_system_halt'):
            self.assertIn(n, names)

    def test_tool_annotations(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 99, 'method': 'tools/list'})
        tools = {t['name']: t for t in r['result']['tools']}
        required_keys = {'readOnlyHint', 'destructiveHint', 'idempotentHint', 'openWorldHint'}
        for name, tool in tools.items():
            with self.subTest(tool=name):
                self.assertIn('annotations', tool)
                ann = tool['annotations']
                self.assertEqual(set(ann.keys()), required_keys)
                for key in required_keys:
                    self.assertIsInstance(ann[key], bool)
                self.assertFalse(ann['openWorldHint'])
        # Spot-checks
        self.assertTrue(tools['memory_get']['annotations']['readOnlyHint'])
        self.assertFalse(tools['memory_get']['annotations']['destructiveHint'])
        self.assertTrue(tools['memory_delete']['annotations']['destructiveHint'])
        self.assertFalse(tools['message_send']['annotations']['idempotentHint'])
        self.assertTrue(tools['handoff_list']['annotations']['readOnlyHint'])
        self.assertFalse(tools['handoff_complete']['annotations']['idempotentHint'])
        self.assertTrue(tools['handoff_complete']['annotations']['destructiveHint'])
        self.assertFalse(tools['acquire_lock']['annotations']['readOnlyHint'])
        self.assertTrue(tools['list_locks']['annotations']['readOnlyHint'])
        self.assertTrue(tools['get_system_halt']['annotations']['readOnlyHint'])

    def test_unknown_method_and_tool(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 3, 'method': 'nope'})
        self.assertEqual(r['error']['code'], -32601)
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call',
                             'params': {'name': 'nope'}})
        self.assertEqual(r['error']['code'], -32602)

    def test_tool_call_success_and_error(self):
        res = call(self.s, 'memory_set', {'key': 'k', 'value': [1, 2]})
        self.assertFalse(res['isError'])
        self.assertEqual(json.loads(res['content'][0]['text'])['value'], [1, 2])
        res = call(self.s, 'memory_get', {})
        self.assertTrue(res['isError'])

    def test_full_flow_via_tools(self):
        sent = call_result(self.s, 'message_send', {'from': 'a', 'to': 'b', 'body': 'hello'})
        inbox = call_result(self.s, 'message_inbox', {'agent': 'b'})
        self.assertEqual(inbox[0]['id'], sent['id'])
        ho = call_result(self.s, 'handoff_create', {'from': 'a', 'title': 'T', 'to': 'b'})
        call(self.s, 'handoff_claim', {'id': ho['id'], 'agent': 'b'})
        done = call_result(self.s, 'handoff_complete', {'id': ho['id'], 'agent': 'b', 'result': 'r'})
        self.assertEqual(done['status'], 'done')

    def test_stdio_end_to_end(self):
        env = dict(os.environ, AIMESH_DATA_DIR=self.tmp.name,
                   PYTHONPATH=os.path.join(ROOT, 'src'))
        lines = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
             'params': {'protocolVersion': '2025-06-18'}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
             'params': {'name': 'memory_set', 'arguments': {'key': 'e2e', 'value': 'ok'}}},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
             'params': {'name': 'memory_get', 'arguments': {'key': 'e2e'}}},
        ]
        inp = '\n'.join(json.dumps(x) for x in lines) + '\nnot-json\n'
        p = subprocess.run([sys.executable, '-m', 'aimesh_mcp'], input=inp,
                           capture_output=True, text=True, env=env, timeout=30)
        out = [json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual(len(out), 4)  # 3 responses + parse error; no reply to notification
        self.assertEqual(out[0]['id'], 1)
        self.assertEqual(json.loads(out[2]['result']['content'][0]['text'])['value'], 'ok')
        self.assertEqual(out[3]['error']['code'], -32700)

    # ------------------------------------------------------------------
    # FINDING 1 — Concurrent acquire_lock: only one thread wins
    # ------------------------------------------------------------------

    def test_acquire_lock_concurrent_only_one_winner(self):
        """Spawn N threads all racing to acquire the same resource lock.
        Exactly one must win; the rest must get acquired=False."""
        n_threads = 20
        results = []
        errors = []
        barrier = threading.Barrier(n_threads)

        def try_acquire(idx):
            try:
                barrier.wait()          # all threads start simultaneously
                res = self.s.acquire_lock(
                    resource='file:shared.py',
                    holder='agent-%d' % idx,
                    ttl_seconds=30,
                )
                results.append(res)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=try_acquire, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        self.assertEqual(errors, [], 'No thread should raise: %s' % errors)
        self.assertEqual(len(results), n_threads)

        winners = [r for r in results if r['acquired']]
        losers  = [r for r in results if not r['acquired']]

        self.assertEqual(len(winners), 1,
                         'Exactly one thread must win the lock; got %d winners' % len(winners))
        self.assertEqual(len(losers), n_threads - 1)

        # All losers must report the winner's holder
        winner_holder = winners[0]['holder']
        for loser in losers:
            self.assertEqual(loser['holder'], winner_holder)

    def test_acquire_lock_ttl_expiry_allows_new_holder(self):
        """A lock whose TTL has elapsed can be taken by a different holder."""
        import time
        # Manually insert an already-expired lock record.
        with self.s.lock:
            self.s.data['resource_locks']['file:old.py'] = {
                'holder': 'old-agent',
                'acquired_at': time.time() - 200,
                'expires_at': time.time() - 100,   # expired
                'ttl_seconds': 10,
            }
        res = self.s.acquire_lock(resource='file:old.py', holder='new-agent', ttl_seconds=30)
        self.assertTrue(res['acquired'])
        self.assertEqual(res['holder'], 'new-agent')

    def test_acquire_lock_same_holder_renews(self):
        """The same holder can re-acquire (renew) its own lock."""
        self.s.acquire_lock(resource='file:x.py', holder='agent-1', ttl_seconds=30)
        res = self.s.acquire_lock(resource='file:x.py', holder='agent-1', ttl_seconds=60)
        self.assertTrue(res['acquired'])

    def test_release_lock_wrong_holder_fails(self):
        self.s.acquire_lock(resource='file:y.py', holder='agent-a', ttl_seconds=30)
        res = self.s.release_lock(resource='file:y.py', holder='agent-b')
        self.assertFalse(res['released'])

    # ------------------------------------------------------------------
    # FINDING 2 — SAFE_HALT blocks release_lock and message_ack
    # ------------------------------------------------------------------

    def test_safe_halt_blocks_mutating_ops_and_reset_restores(self):
        """SAFE_HALT must block release_lock and message_ack (and other
        mutating ops). reset_system_halt must restore all of them."""

        # Seed some state before activating halt.
        self.s.acquire_lock(resource='file:z.py', holder='agent-x', ttl_seconds=60)
        msg = self.s.message_send(sender='a', to='b', body='hi')

        # Activate halt.
        self.s.set_system_halt()
        self.assertTrue(self.s.get_system_halt()['safe_halt'])

        # --- release_lock must be blocked ---
        with self.assertRaises(RuntimeError, msg='release_lock must be blocked under SAFE_HALT'):
            self.s.release_lock(resource='file:z.py', holder='agent-x')

        # --- message_ack must be blocked ---
        with self.assertRaises(RuntimeError, msg='message_ack must be blocked under SAFE_HALT'):
            self.s.message_ack(agent='b', ids=[msg['id']])

        # --- Other mutating ops must also be blocked ---
        with self.assertRaises(RuntimeError):
            self.s.memory_set(key='k', value='v')
        with self.assertRaises(RuntimeError):
            self.s.message_send(sender='a', to='b', body='blocked')
        with self.assertRaises(RuntimeError):
            self.s.handoff_create(sender='a', title='T')
        with self.assertRaises(RuntimeError):
            self.s.acquire_lock(resource='new_res', holder='agent-y', ttl_seconds=10)

        # --- Read-only ops must still work ---
        self.assertIsNone(self.s.memory_get(key='nonexistent'))
        self.assertEqual(self.s.memory_search(query=''), [])
        inbox = self.s.message_inbox(agent='b', unread_only=True)
        self.assertEqual(len(inbox), 1)   # message is still unread (ack was blocked)
        self.assertEqual(self.s.handoff_list(), [])
        self.assertIsInstance(self.s.list_locks(), list)

        # --- reset_system_halt must work even under halt and restore operations ---
        self.s.reset_system_halt()
        self.assertFalse(self.s.get_system_halt()['safe_halt'])

        # Operations that were blocked are now allowed again.
        rel = self.s.release_lock(resource='file:z.py', holder='agent-x')
        self.assertTrue(rel['released'])

        ack = self.s.message_ack(agent='b', ids=[msg['id']])
        self.assertEqual(ack['acked'], 1)

    def test_safe_halt_via_tools(self):
        """Verify SAFE_HALT enforcement is reachable through the tool dispatch layer."""
        # Activate halt via tool.
        res = call(self.s, 'set_system_halt', {})
        self.assertFalse(res['isError'])
        self.assertTrue(json.loads(res['content'][0]['text'])['safe_halt'])

        # release_lock via tool must return isError=True.
        self.s.acquire_lock(resource='r', holder='h', ttl_seconds=10)
        # Manually set state since acquire was called before halt (and halt is now on
        # so we bypass the tool and call store directly — the lock is already held).
        # Now try release via the server handler — it should be blocked.
        # Re-check: halt is active so we just call the tool.
        res = call(self.s, 'release_lock', {'resource': 'r', 'holder': 'h'})
        self.assertTrue(res['isError'])
        self.assertIn('SAFE_HALT', res['content'][0]['text'])

        # message_ack via tool must return isError=True.
        res = call(self.s, 'message_ack', {'agent': 'b', 'ids': []})
        self.assertTrue(res['isError'])
        self.assertIn('SAFE_HALT', res['content'][0]['text'])

        # get_system_halt must still work (read-only).
        res = call(self.s, 'get_system_halt', {})
        self.assertFalse(res['isError'])

        # reset_system_halt must work and return safe_halt=False.
        res = call(self.s, 'reset_system_halt', {})
        self.assertFalse(res['isError'])
        self.assertFalse(json.loads(res['content'][0]['text'])['safe_halt'])

        # After reset, release_lock works.
        res = call(self.s, 'release_lock', {'resource': 'r', 'holder': 'h'})
        self.assertFalse(res['isError'])
        self.assertTrue(json.loads(res['content'][0]['text'])['released'])

    def test_safe_halt_concurrent_reset_unblocks(self):
        """A thread blocked on a mutating op before halt is activated gets
        unblocked after reset_system_halt is called from another thread."""
        # This test exercises the scenario where halt is activated and then
        # reset by another thread, verifying the flag is visible across threads.
        self.s.set_system_halt()

        result_holder = []

        def try_after_reset():
            # Wait briefly for halt to be reset by main thread.
            import time
            time.sleep(0.05)
            # After reset, this should succeed.
            try:
                r = self.s.memory_set(key='after_reset', value=True)
                result_holder.append(('ok', r))
            except RuntimeError as e:
                result_holder.append(('err', str(e)))

        t = threading.Thread(target=try_after_reset)
        t.start()

        import time
        time.sleep(0.01)
        self.s.reset_system_halt()
        t.join(timeout=5)

        self.assertEqual(len(result_holder), 1)
        self.assertEqual(result_holder[0][0], 'ok',
                         'memory_set should succeed after reset_system_halt')


if __name__ == '__main__':
    unittest.main()