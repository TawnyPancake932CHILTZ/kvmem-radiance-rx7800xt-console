import base64
import socket
import sys
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import console_web as web


def bing_link(target):
    encoded = base64.urlsafe_b64encode(target.encode()).decode().rstrip('=')
    return 'https://www.bing.com/ck/a?u=a1' + encoded


def search_html(count=2, snippet='摘要'):
    rows = ''.join(f'<li class="b_algo"><h2><a href="{bing_link("https://example.com/"+str(i))}">标题 {i}</a></h2><p>{snippet} {i}</p></li>' for i in range(count))
    return '<html><ol id="b_results">' + rows + '</ol></html>'


class Headers(Message):
    def __init__(self, content_type='text/html; charset=utf-8'):
        super().__init__()
        self['Content-Type'] = content_type


class ConsoleWebTests(unittest.TestCase):
    def test_results_restore_real_links_and_bound_prompt(self):
        calls = []
        def fetch(url, timeout, limit, **kwargs):
            calls.append(url)
            if kwargs.get('search'):
                return search_html(6, '很长的摘要' * 200)
            return '<html><body><script>不应出现</script><p>' + ('网页正文甲乙丙丁' * 500) + '</p></body></html>'
        public, prompt = web.search_web('测试问题', fetcher=fetch)
        self.assertEqual(len(public['results']), web.MAX_RESULTS)
        self.assertEqual(public['results'][0]['url'], 'https://example.com/0')
        self.assertTrue(public['results'][0]['content_loaded'])
        self.assertNotIn('不应出现', prompt)
        self.assertLessEqual(len(prompt), web.MAX_PROMPT + 20)
        self.assertEqual(len(calls), 3)
        self.assertIn('[1]', prompt)
        self.assertLessEqual(len(public['results'][0]['snippet']), web.MAX_SNIPPET)
        self.assertIn('网页摘录：', prompt)

    def test_no_results_is_explicit(self):
        with self.assertRaisesRegex(web.WebSearchError, '没有返回可用结果'):
            web.search_web('无结果', fetcher=lambda *a, **k: '<ol><li class="b_no">没有结果</li></ol>')

    def test_failed_pages_keep_search_snippets(self):
        def fetch(url, timeout, limit, **kwargs):
            if kwargs.get('search'):
                return search_html(1)
            raise web.WebSearchError('timeout')
        public, prompt = web.search_web('保留摘要', fetcher=fetch)
        self.assertFalse(public['results'][0]['content_loaded'])
        self.assertIn('摘要：摘要 0', prompt)

    def test_non_html_and_undecodable_content_are_rejected(self):
        with self.assertRaisesRegex(web.WebSearchError, '不是 HTML'):
            web.decode_content(Headers('application/octet-stream'), b'abc')
        with self.assertRaisesRegex(web.WebSearchError, '编码无法识别'):
            web.decode_content(Headers('text/html; charset=utf-8'), b'\xff\xfe\xff')

    def test_gb18030_page_is_decoded(self):
        text = web.decode_content(Headers('text/html; charset=gb18030'), '<p>中文内容</p>'.encode('gb18030'))
        self.assertIn('中文内容', text)

    def test_local_page_targets_are_rejected(self):
        self.assertIsNone(web.public_url('http://127.0.0.1:18380/secret'))
        self.assertIsNone(web.public_url('http://localhost/secret'))
        self.assertIsNone(web.public_url('file:///etc/passwd'))

    def test_latest_user_text_supports_multimodal_arrays(self):
        messages = [
            {'role': 'user', 'content': '旧问题'},
            {'role': 'assistant', 'content': '旧回答'},
            {'role': 'user', 'content': [{'type': 'text', 'text': '新问题'}, {'type': 'image_url', 'image_url': {'url': 'x'}}]},
        ]
        self.assertEqual(web.latest_user_text(messages), '新问题')

    def test_timeout_has_readable_error(self):
        error = urllib.error.URLError(socket.timeout('timed out'))
        with patch.object(web.urllib.request, 'build_opener') as build:
            build.return_value.open.side_effect = error
            with self.assertRaisesRegex(web.WebSearchError, '超时'):
                web.fetch_html('https://www.bing.com/search?q=x', 1, 100, search=True)


if __name__ == '__main__':
    unittest.main()
