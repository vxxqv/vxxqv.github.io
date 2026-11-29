"""Check the portfolio page's offline navigation and local stylesheet."""

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import unittest


class PortfolioPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = Counter()
        self.fragments = set()
        self.links = set()
        self.stylesheets = set()
        self.images = {}
        self.has_title = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("id"):
            self.ids[attributes["id"]] += 1
        href = attributes.get("href", "")
        if tag == "a" and href:
            self.links.add(href)
        if tag == "a" and href.startswith("#") and len(href) > 1:
            self.fragments.add(href[1:])
        if tag == "link" and attributes.get("rel") == "stylesheet":
            self.stylesheets.add(href)
        if tag == "img" and attributes.get("src"):
            self.images[attributes["src"]] = attributes.get("alt", "")
        if tag == "title":
            self.has_title = True


class PortfolioTest(unittest.TestCase):
    def test_title_stylesheet_and_navigation(self):
        root = Path(__file__).resolve().parents[1]
        page = PortfolioPage()
        page.feed((root / "index.html").read_text(encoding="utf-8"))
        self.assertTrue(page.has_title)
        self.assertIn("style.css", page.stylesheets)
        self.assertGreater((root / "style.css").stat().st_size, 0)
        self.assertTrue(page.fragments)
        for fragment in page.fragments:
            with self.subTest(fragment=fragment):
                self.assertEqual(page.ids[fragment], 1)

    def test_benchmark_preview_has_an_image_and_alt_text(self):
        root = Path(__file__).resolve().parents[1]
        page = PortfolioPage()
        page.feed((root / "index.html").read_text(encoding="utf-8"))
        source = "assets/openomicsbench-example.jpg"
        self.assertTrue(page.images.get(source))
        self.assertGreater((root / source).stat().st_size, 0)

    def test_software_cards_use_latest_release_links(self):
        root = Path(__file__).resolve().parents[1]
        page = PortfolioPage()
        page.feed((root / "index.html").read_text(encoding="utf-8"))
        for tool in ("omics-design-audit", "hgnc-release-audit", "spatial-qc-ledger",
                     "donor-split-audit", "cellmeta-receipt", "counts-matrix-receipt"):
            with self.subTest(tool=tool):
                prefix = f"https://github.com/vxxqv/{tool}/releases/"
                self.assertEqual({link for link in page.links if link.startswith(prefix)}, {prefix + "latest"})
