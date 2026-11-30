from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
import re
import struct
import unittest
from urllib.parse import urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
BASE = "https://vxxqv.github.io"
SITEMAP_NS = {"site": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class SocialHead(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.canonical = []
        self.meta = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        if not self.in_head:
            return
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs.get("href"))
        if tag == "meta":
            name = attrs.get("property") or attrs.get("name")
            self.meta[name].append(attrs.get("content"))

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False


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

    def test_social_preview_metadata_matches_the_local_card(self):
        image_path = "assets/portfolio-social-card.png"
        with (ROOT / image_path).open("rb") as image:
            header = image.read(24)
        self.assertEqual(header[:16], b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        width, height = struct.unpack(">II", header[16:24])
        self.assertEqual((width, height), (1200, 630))

        routes = {
            "/": ("profile", "Vivaan Patni | Research and software"),
            "/guides/receipt-review/": ("article", "When a receipt needs review | Vivaan Patni"),
            "/guides/release-verification/": ("article", "Verify or cite a tool release | Vivaan Patni"),
            "/guides/single-cell-handoff/": ("article", "Audit a single-cell handoff | Vivaan Patni"),
        }
        for route, (page_type, title) in routes.items():
            with self.subTest(route=route):
                page = SocialHead()
                page.feed((ROOT / route.strip("/") / "index.html").read_text(encoding="utf-8"))
                meta = page.meta
                self.assertEqual(page.canonical, [BASE + route])
                self.assertEqual(meta["og:url"], page.canonical)
                self.assertEqual(meta["og:type"], [page_type])
                self.assertEqual(meta["og:site_name"], ["Vivaan Patni"])
                self.assertEqual(meta["twitter:card"], ["summary_large_image"])
                self.assertEqual(meta["og:title"], [title])
                self.assertEqual(len(meta["description"]), 1)
                self.assertTrue(meta["description"][0].strip())
                self.assertEqual(meta["og:description"], meta["description"])
                self.assertEqual(meta["og:image"], [f"{BASE}/{image_path}"])
                self.assertEqual(meta["og:image:type"], ["image/png"])
                self.assertEqual(meta["og:image:width"], [str(width)])
                self.assertEqual(meta["og:image:height"], [str(height)])
                self.assertEqual(len(meta["og:image:alt"]), 1)
                self.assertTrue(meta["og:image:alt"][0].strip())
                for field in ("title", "description", "image", "image:alt"):
                    self.assertEqual(meta[f"twitter:{field}"], meta[f"og:{field}"])
