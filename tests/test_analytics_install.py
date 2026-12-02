import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


script = Path(__file__).resolve().parents[1] / ".github/actions/web-analytics/instrument.py"
spec = importlib.util.spec_from_file_location("analytics_install", script)
analytics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analytics)


class HostedPagesTests(unittest.TestCase):
    def test_nested_protected_page_and_repeat_build(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {"GITHUB_REPOSITORY": "vxxqv/example"}):
            root = Path(directory)
            page = root / "guide/index.html"
            page.parent.mkdir()
            page.write_text(
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                'script-src \'self\'; connect-src \'none\'; form-action \'none\'">\n<body>Guide</body>',
                encoding="utf-8",
            )
            analytics.instrument(root)
            html = page.read_text(encoding="utf-8")
            policy = __import__("html").unescape(html)
            self.assertIn('src="../web-analytics.js"', html)
            self.assertIn("connect-src https://cloudflareinsights.com/cdn-cgi/rum", policy)
            self.assertIn("form-action 'none'", policy)
            self.assertIn("https://vxxqv.github.io/example/web-analytics.js", policy)
            self.assertEqual((root / "web-analytics.js").read_bytes(), analytics.JS.read_bytes())
            analytics.instrument(root)
            self.assertEqual(html, page.read_text(encoding="utf-8"))

    def test_existing_beacon_stays_single(self):
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "index.html"
            html = f'<body><script src="{analytics.BEACON}"></script></body>'
            page.write_text(html, encoding="utf-8")
            analytics.instrument(page.parent)
            self.assertEqual(page.read_text(encoding="utf-8"), html)

