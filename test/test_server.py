import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'src'))

from aimesh_mcp.server import handle
from aimesh_mcp.store import Store


def call(store, name, args, mid=1):
    r = handle(store, {'jsonrpc': '2.0', 'id': mid, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
    return r['result']


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = Store(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_initialize_and_version_negotiation(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05'}})
        self.assertEqual(r['result']['protocolVersion'], '2024-11-05')
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '1999-01-01'}})
        self.assertEqual(r['result']['protocolVersion'], '2025-06-18')

    def test_notification_returns_none(self):
        self.assertIsNone(handle(self.s, {'jsonrpc': '2.0', 'method': 'notifications/initialized'}))

    def test_tools_list_has_all_tools(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
        names = {t['name'] for t in r['result']['tools']}
        self.assertEqual(len(names), 11)
        for n in ('memory_set', 'message_send', 'handoff_create', 'handoff_complete'):
            self.assertIn(n, names)

    def test_tool_annotations(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 99, 'method': 'tools/list'})
        tools = {t['name']: t for t in r['result']['tools']}
        self.assertEqual(len(tools), 11)

        required_keys = {'readOnlyHint', 'destructiveHint', 'idempotentHint', 'openWorldHint'}

        for name, tool in tools.items():
            with self.subTest(tool=name):
                self.assertIn('annotations', tool, f'{name} missing annotations')
                ann = tool['annotations']
                self.assertEqual(set(ann.keys()), required_keys,
                                 f'{name} annotations keys mismatch')
                for key in required_keys:
                    self.assertIsInstance(ann[key], bool,
                                          f'{name}.{key} must be bool')
                self.assertFalse(ann['openWorldHint'],
                                 f'{name}.openWorldHint must be False')

        # Spot-check specific values from the spec table
        self.assertTrue(tools['memory_get']['annotations']['readOnlyHint'])
        self.assertFalse(tools['memory_get']['annotations']['destructiveHint'])
        self.assertTrue(tools['memory_get']['annotations']['idempotentHint'])
        self.assertTrue(tools['memory_delete']['annotations']['destructiveHint'])
        self.assertFalse(tools['message_send']['annotations']['idempotentHint'])
        self.assertTrue(tools['handoff_list']['annotations']['readOnlyHint'])
        self.assertFalse(tools['handoff_complete']['annotations']['idempotentHint'])
        self.assertTrue(tools['handoff_complete']['annotations']['destructiveHint'])

    def test_unknown_method_and_tool(self):
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 3, 'method': 'nope'})
        self.assertEqual(r['error']['code'], -32601)
        r = handle(self.s, {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'nope'}})
        self.assertEqual(r['error']['code'], -32602)

    def test_tool_call_success_and_error(self):
        res = call(self.s, 'memory_set', {'key': 'k', 'value': [1, 2]})
        self.assertFalse(res['isError'])
        self.assertEqual(json.loads(res['content'][0]['text'])['value'], [1, 2])
        res = call(self.s, 'memory_get', {})
        self.assertTrue(res['isError'])

    def test_full_flow_via_tools(self):
        sent = json.loads(call(self.s, 'message_send', {'from': 'a', 'to': 'b', 'body': 'hello'})['content'][0]['text'])
        inbox = json.loads(call(self.s, 'message_inbox', {'agent': 'b'})['content'][0]['text'])
        self.assertEqual(inbox[0]['id'], sent['id'])
        ho = json.loads(call(self.s, 'handoff_create', {'from': 'a', 'title': 'T', 'to': 'b'})['content'][0]['text'])
        call(self.s, 'handoff_claim', {'id': ho['id'], 'agent': 'b'})
        done = json.loads(call(self.s, 'handoff_complete', {'id': ho['id'], 'agent': 'b', 'result': 'r'})['content'][0]['text'])
        self.assertEqual(done['status'], 'done')

    def test_stdio_end_to_end(self):
        env = dict(os.environ, AIMESH_DATA_DIR=self.tmp.name, PYTHONPATH=os.path.join(ROOT, 'src'))
        lines = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'memory_set', 'arguments': {'key': 'e2e', 'value': 'ok'}}},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'memory_get', 'arguments': {'key': 'e2e'}}},
        ]
        inp = '\n'.join(json.dumps(x) for x in lines) + '\nnot-json\n'
        p = subprocess.run([sys.executable, '-m', 'aimesh_mcp'], input=inp, capture_output=True, text=True, env=env, timeout=30)
        out = [json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual(len(out), 4)  # 3 responses + parse error, no reply to notification
        self.assertEqual(out[0]['id'], 1)
        self.assertEqual(json.loads(out[2]['result']['content'][0]['text'])['value'], 'ok')
        self.assertEqual(out[3]['error']['code'], -32700)


if __name__ == '__main__':
    unittest.main()
