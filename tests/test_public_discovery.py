from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
BASE = "https://vxxqv.github.io"
SITEMAP_NS = {"site": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class PublicDiscoveryTest(unittest.TestCase):
    def test_sitemap_lists_only_site_pages_once(self):
        document = ElementTree.parse(ROOT / "sitemap.xml")
        urls = [item.text for item in document.findall("site:url/site:loc", SITEMAP_NS)]
        self.assertEqual(len(set(urls)), len(urls))
        self.assertTrue(urls)
        for address in urls:
            url = urlsplit(address)
            with self.subTest(url=address):
                self.assertEqual(url.scheme, "https")
                self.assertEqual(url.netloc, "vxxqv.github.io")
                self.assertFalse(url.query or url.fragment)
                self.assertTrue(url.path.endswith(("/", ".html")))
                self.assertNotIn("/index.html", url.path)
        pages = [ROOT / "index.html", *sorted((ROOT / "guides").glob("*/index.html"))]
        for page in pages:
            with self.subTest(page=page):
                html = page.read_text(encoding="utf-8")
                canonical = re.search(r'<link rel="canonical" href="([^"]+)">', html)
                self.assertIsNotNone(canonical)
                self.assertIn(canonical.group(1), urls)

    def test_robots_advertises_the_sitemap(self):
        robots = (ROOT / "robots.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn(f"Sitemap: {BASE}/sitemap.xml", robots)
