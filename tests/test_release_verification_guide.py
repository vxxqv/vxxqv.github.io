import json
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
            "hgnc-release-audit": ("guide", "24665757"),
            "spatial-qc-ledger": ("guide", "24664016"),
            "donor-split-audit": ("guide", "24664330"),
            "cellmeta-receipt": ("guide", "24666116"),
            "counts-matrix-receipt": ("guide", "24664507"),
            "table-contract-check": ("install", "24663897"),
        }
        for tool, (anchor, record) in tools.items():
            with self.subTest(tool=tool):
                self.assertIn(f"https://github.com/vxxqv/{tool}/releases/latest", links)
                self.assertIn(f"https://vxxqv.github.io/{tool}/#{anchor}", links)
                self.assertIn(f"https://doi.org/10.5281/zenodo.{record}", links)
        example = "https://github.com/vxxqv/cellmeta-receipt/releases/download/v0.4.0/"
        self.assertEqual(
            {link for link in links if "/releases/download/" in link},
            {
                example + "cellmeta_receipt-0.4.0-py3-none-any.whl",
                example + "SHA256SUMS.txt",
                "https://github.com/vxxqv/workflow-verification-skills/releases/download/v0.4.0/check-source-archive.zip",
            },
        )
        self.assertIn("https://github.com/vxxqv/cellmeta-receipt/releases/tag/v0.4.0", links)
        self.assertIn("https://doi.org/10.5281/zenodo.24666116", links)

    def test_source_archive_example_pins_the_record_and_full_commit(self):
        path = GUIDE / "index.html"
        page = read_page(path)
        html = path.read_text(encoding="utf-8")
        self.assertIn("source-archive", page.ids)
        self.assertIn("source-archive-commands", page.ids)
        self.assertIn("https://doi.org/10.5281/zenodo.24665532", page.links)
        self.assertIn("https://zenodo.org/records/24665532/files/resultreview-v0.2.0-source.zip?download=1", page.links)
        self.assertIn("--commit 51ff9952daa6a525fb6f54c44ec14ae9c005a887", html)
        self.assertIn("--prefix resultreview-v0.2.0/", html)

    def test_archive_verification_record_pins_versions_and_digests(self):
        page = read_page(GUIDE / "index.html")
        record = "archive-checks-2026-11-30.json"
        self.assertIn(record, page.links)
        archive = json.loads((GUIDE / record).read_text(encoding="utf-8"))
        self.assertEqual(archive["verification_date"], "2026-11-30")
        rows = archive["releases"]
        self.assertEqual(len(rows), 11)
        self.assertEqual(len({row["source_doi"] for row in rows}), len(rows))
        self.assertEqual(sum(row["matched_files"] for row in rows), archive["verified_source_files"])
        self.assertEqual(archive["verified_source_files"], 545)
        for row in rows:
            with self.subTest(project=row["project"]):
                self.assertRegex(row["source_sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(row["git_commit"], r"^[0-9a-f]{40}$")
                self.assertTrue(row["release"].endswith("/releases/tag/" + row["tag"]))
                self.assertTrue(row["source_doi"].startswith("https://doi.org/10.5281/zenodo."))
                self.assertTrue(row["source_filename"].endswith(".zip"))
