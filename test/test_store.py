import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from aimesh_mcp.store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_memory_roundtrip_and_version(self):
        r1 = self.s.memory_set(key='a', value={'x': 1}, tags=['t1'])
        self.assertEqual(r1['version'], 1)
        r2 = self.s.memory_set(key='a', value='new')
        self.assertEqual(r2['version'], 2)
        self.assertEqual(r2['created_at'], r1['created_at'])
        self.assertEqual(self.s.memory_get(key='a')['value'], 'new')
        self.assertIsNone(self.s.memory_get(key='missing'))

    def test_memory_namespace_isolation(self):
        self.s.memory_set(key='k', value=1, namespace='n1')
        self.s.memory_set(key='k', value=2, namespace='n2')
        self.assertEqual(self.s.memory_get(key='k', namespace='n1')['value'], 1)
        self.assertEqual(self.s.memory_get(key='k', namespace='n2')['value'], 2)

    def test_memory_search_and_delete(self):
        self.s.memory_set(key='plan', value='build the mesh', tags=['goal'])
        self.s.memory_set(key='note', value='unrelated')
        self.assertEqual(len(self.s.memory_search(query='MESH')), 1)
        self.assertEqual(len(self.s.memory_search(tag='goal')), 1)
        self.assertEqual(len(self.s.memory_search()), 2)
        self.assertTrue(self.s.memory_delete(key='plan')['deleted'])
        self.assertFalse(self.s.memory_delete(key='plan')['deleted'])

    def test_memory_requires_key(self):
        with self.assertRaises(ValueError):
            self.s.memory_set(value=1)

    def test_persistence_across_instances(self):
        self.s.memory_set(key='p', value='persist')
        self.s.message_send(sender='a', to='b', body='hi')
        s2 = Store(self.tmp.name)
        self.assertEqual(s2.memory_get(key='p')['value'], 'persist')
        self.assertEqual(len(s2.message_inbox(agent='b')), 1)

    def test_corrupt_file_recovery(self):
        self.s.memory_set(key='p', value=1)
        with open(self.s.file, 'w') as f:
            f.write('{not json')
        s2 = Store(self.tmp.name)
        self.assertIsNone(s2.memory_get(key='p'))
        self.assertTrue(any('corrupt' in n for n in os.listdir(self.tmp.name)))

    def test_messages_direct_broadcast_ack(self):
        m = self.s.message_send(sender='a', to='b', body='direct')
        self.s.message_send(sender='a', to='*', body='all')
        self.assertEqual(len(self.s.message_inbox(agent='b')), 2)
        self.assertEqual(len(self.s.message_inbox(agent='c')), 1)
        self.assertEqual(self.s.message_ack(agent='b', ids=[m['id']])['acked'], 1)
        self.assertEqual(self.s.message_ack(agent='b', ids=[m['id']])['acked'], 0)
        self.assertEqual(len(self.s.message_inbox(agent='b')), 1)
        self.assertEqual(len(self.s.message_inbox(agent='b', unread_only=False)), 2)
        # ack by b must not affect c's broadcast view
        self.assertEqual(len(self.s.message_inbox(agent='c')), 1)

    def test_ack_wrong_recipient_ignored(self):
        m = self.s.message_send(sender='a', to='b', body='x')
        self.assertEqual(self.s.message_ack(agent='c', ids=[m['id']])['acked'], 0)

    def test_message_validation(self):
        with self.assertRaises(ValueError):
            self.s.message_send(sender='a', to='b')
        with self.assertRaises(ValueError):
            self.s.message_send(to='b', body='x')

    def test_handoff_lifecycle(self):
        h = self.s.handoff_create(sender='a', title='t', next_steps='do it')
        self.assertEqual(h['next_steps'], ['do it'])
        self.assertEqual(h['status'], 'open')
        c = self.s.handoff_claim(id=h['id'], agent='b')
        self.assertEqual(c['status'], 'claimed')
        with self.assertRaises(ValueError):
            self.s.handoff_claim(id=h['id'], agent='c')
        with self.assertRaises(ValueError):
            self.s.handoff_complete(id=h['id'], agent='c')
        d = self.s.handoff_complete(id=h['id'], agent='b', result='ok')
        self.assertEqual(d['status'], 'done')
        self.assertEqual(d['result'], 'ok')
        self.assertEqual(len(self.s.handoff_list(status='done')), 1)

    def test_handoff_addressed(self):
        h = self.s.handoff_create(sender='a', title='t', to='b')
        with self.assertRaises(ValueError):
            self.s.handoff_claim(id=h['id'], agent='c')
        self.assertEqual(len(self.s.handoff_list(agent='c')), 0)
        self.assertEqual(len(self.s.handoff_list(agent='b')), 1)

    def test_handoff_complete_before_claim_and_unknown(self):
        h = self.s.handoff_create(sender='a', title='t')
        with self.assertRaises(ValueError):
            self.s.handoff_complete(id=h['id'], agent='b')
        with self.assertRaises(ValueError):
            self.s.handoff_claim(id='nope', agent='b')


if __name__ == '__main__':
    unittest.main()
