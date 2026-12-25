import io
import json
import socket
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from console_chat import ChatBridge
from console_web import WebSearchError


class MockEngine(ThreadingHTTPServer):
    daemon_threads = True
    requests = []


class EngineHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.requests.append(body)
        content = (b'data: {"id":"mock","choices":[{"delta":{"content":"answer"},"finish_reason":"stop"}]}\n\n'
                   b'data: [DONE]\n\n')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)


class FakeControl:
    def __init__(self, url, instance):
        self.url = url
        self.instance = instance
        self.lock = threading.RLock()

    def status(self):
        return {'state': 'ready', 'url': self.url, 'instance': self.instance,
                'active_config': {'parameters': {'Backend': 'radiance'}}}

    def monitor_authorization(self):
        return None


class BrowserHandler:
    def __init__(self, instance, request_id='request-1'):
        self.headers = {'X-KVMem-Request': request_id, 'X-KVMem-Instance': instance}
        self.connection, self.client = socket.socketpair()
        self.wfile = io.BytesIO()
        self.close_connection = False

    def send_response(self, *args): pass
    def send_header(self, *args): pass
    def end_headers(self): pass

    def close(self):
        self.connection.close()
        self.client.close()


class ChatWebIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = MockEngine(('127.0.0.1', 0), EngineHandler)
        self.engine.requests = []
        self.thread = threading.Thread(target=self.engine.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.engine.server_port}'
        self.control = FakeControl(self.url, 'instance-1')
        self.bridge = ChatBridge(self.control)

    def tearDown(self):
        self.engine.shutdown()
        self.engine.server_close()
        self.thread.join(timeout=2)

    def payload(self, **extra):
        return {'messages': [{'role': 'user', 'content': 'offline question'}], **extra}

    def run_chat(self, payload):
        handler = BrowserHandler(self.control.instance)
        try:
            self.bridge.stream(handler, payload)
            return handler.wfile.getvalue().decode()
        finally:
            handler.close()

    def test_offline_never_calls_search_and_forwards_original_history(self):
        with patch('console_chat.search_web', side_effect=AssertionError('offline search attempted')) as search:
            output = self.run_chat(self.payload())
        search.assert_not_called()
        self.assertEqual(len(self.engine.requests), 1)
        sent = self.engine.requests[0]
        self.assertNotIn('web_search', sent)
        self.assertEqual(sent['messages'], self.payload()['messages'])
        self.assertIn('answer', output)

    def test_explicit_false_also_never_calls_search(self):
        with patch('console_chat.search_web', side_effect=AssertionError('offline search attempted')) as search:
            self.run_chat(self.payload(web_search=False))
        search.assert_not_called()
        self.assertNotIn('web_search', self.engine.requests[0])

    def test_online_injects_bounded_prompt_and_emits_clickable_source_data(self):
        public = {'provider': 'Bing', 'query': 'offline question', 'results': [
            {'id': 1, 'title': 'Example', 'url': 'https://example.com/', 'snippet': 'snippet', 'content_loaded': True}
        ]}
        with patch('console_chat.search_web', return_value=(public, 'bounded web prompt')) as search:
            output = self.run_chat(self.payload(web_search=True))
        search.assert_called_once_with('offline question')
        sent = self.engine.requests[0]
        self.assertNotIn('web_search', sent)
        self.assertEqual(sent['messages'][-2:], [
            {'role': 'system', 'content': 'bounded web prompt'},
            {'role': 'user', 'content': 'offline question'},
        ])
        self.assertIn('"web_search"', output)
        self.assertIn('https://example.com/', output)
        self.assertIn('answer', output)
        self.assertEqual(self.bridge.records['request-1']['web_search'], public)

    def test_search_failure_never_starts_inference(self):
        with patch('console_chat.search_web', side_effect=WebSearchError('no usable results')):
            with self.assertRaisesRegex(WebSearchError, 'no usable results'):
                self.run_chat(self.payload(web_search=True))
        self.assertEqual(self.engine.requests, [])

    def test_non_boolean_flag_is_rejected_without_network_or_inference(self):
        with patch('console_chat.search_web') as search:
            with self.assertRaisesRegex(ValueError, 'must be boolean'):
                self.run_chat(self.payload(web_search='yes'))
        search.assert_not_called()
        self.assertEqual(self.engine.requests, [])


if __name__ == '__main__':
    unittest.main()
