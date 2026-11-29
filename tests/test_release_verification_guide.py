from pathlib import Path
import unittest
from urllib.parse import unquote, urlsplit

from test_receipt_review_guide import read_page


ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "guides" / "release-verification"


class ReleaseVerificationGuideTest(unittest.TestCase):
    def test_relative_navigation_and_styles(self):
        page = read_page(GUIDE / "index.html")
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

    def test_release_directory_and_pinned_example(self):
        links = read_page(GUIDE / "index.html").links
        tools = {
            "omics-design-audit": ("cli", "24664339"),
            "hgnc-release-audit": ("guide", "24663461"),
            "spatial-qc-ledger": ("guide", "24664016"),
            "donor-split-audit": ("guide", "24664330"),
            "cellmeta-receipt": ("guide", "24664720"),
            "counts-matrix-receipt": ("guide", "24664507"),
        }
        for tool, (anchor, record) in tools.items():
            with self.subTest(tool=tool):
                self.assertIn(f"https://github.com/vxxqv/{tool}/releases/latest", links)
                self.assertIn(f"https://vxxqv.github.io/{tool}/#{anchor}", links)
                self.assertIn(f"https://doi.org/10.5281/zenodo.{record}", links)
        example = "https://github.com/vxxqv/cellmeta-receipt/releases/download/v0.2.1/"
        self.assertEqual(
            {link for link in links if "/releases/download/" in link},
            {example + "cellmeta_receipt-0.2.1-py3-none-any.whl", example + "SHA256SUMS.txt"},
        )
        self.assertIn("https://github.com/vxxqv/cellmeta-receipt/releases/tag/v0.2.1", links)
        self.assertIn("https://doi.org/10.5281/zenodo.24664720", links)
