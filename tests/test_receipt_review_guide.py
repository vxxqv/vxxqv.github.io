from pathlib import Path
import unittest
from urllib.parse import unquote, urlsplit

from test_handoff_guide import LinkInventory


ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "guides" / "receipt-review"


def read_page(path):
    page = LinkInventory()
    page.feed(path.read_text(encoding="utf-8"))
    return page


class ReceiptReviewGuideTest(unittest.TestCase):
    def test_relative_assets_and_anchor_targets(self):
        page = read_page(GUIDE / "index.html")
        jumps = {"design", "donor", "spatial", "hgnc", "cellmeta", "counts"}
        self.assertEqual({link[1:] for link in page.links if link.startswith("#")}, jumps | {"content", "sharing"})
        for link in sorted(page.links):
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            with self.subTest(link=link):
                target = (GUIDE / unquote(url.path)).resolve()
                self.assertTrue(target.is_relative_to(ROOT))
                if target.is_dir():
                    target /= "index.html"
                self.assertTrue(target.is_file())
                if url.fragment:
                    self.assertIn(url.fragment, read_page(target).ids)

    def test_example_links_point_to_exact_json_reports(self):
        prefix = "https://vxxqv.github.io/"
        examples = {
            "omics-design-audit": ("confounded.json", "confounded-counts.json"),
            "cellmeta-receipt": ("receipt.json", "axis-positional.json"),
            "counts-matrix-receipt": ("drift.json", "drift-summary.json"),
            "donor-split-audit": ("report.json", "unresolved.json"),
            "spatial-qc-ledger": ("ledger.json",),
            "hgnc-release-audit": ("receipt.json",),
        }
        actual = {link for link in read_page(GUIDE / "index.html").links if link.endswith(".json")}
        expected = {prefix + project + "/examples/" + name for project, names in examples.items() for name in names}
        self.assertEqual(actual, expected)
