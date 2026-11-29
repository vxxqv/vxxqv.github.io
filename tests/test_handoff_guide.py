"""Verify the guide links, reproducible ZIP, and receipt evidence offline."""

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from scripts.build_handoff_archive import ARCHIVE, build, source_paths


ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "guides" / "single-cell-handoff"


class LinkInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()
        self.ids = set()
        self.downloads = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("href"):
            self.links.add(values["href"])
        if values.get("id"):
            if values["id"] in self.ids:
                raise ValueError(f"duplicate element ID {values['id']!r}")
            self.ids.add(values["id"])
        if tag == "a" and "download" in values:
            self.downloads.add(values["href"])


class HandoffGuideTest(unittest.TestCase):
    def test_toolkit_navigation_points_to_the_guide_and_examples(self):
        portfolio = LinkInventory()
        portfolio.feed((ROOT / "index.html").read_text(encoding="utf-8"))
        guide = LinkInventory()
        guide.feed((GUIDE / "index.html").read_text(encoding="utf-8"))
        route = "guides/single-cell-handoff/"
        guide_links = {link for link in portfolio.links if link.startswith(route)}
        self.assertEqual(guide_links, {route, route + "#metadata-drift", route + "#counts-drift",
                                       route + "#observation-binding"})
        for link in guide_links:
            fragment = urlsplit(link).fragment
            if fragment:
                self.assertIn(fragment, guide.ids)

    def test_relative_assets_and_navigation(self):
        page = LinkInventory()
        page.feed((GUIDE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(ARCHIVE, page.downloads)
        self.assertIn("SHA256SUMS.txt", page.downloads)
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
                    destination = LinkInventory()
                    destination.feed(target.read_text(encoding="utf-8"))
                    self.assertIn(url.fragment, destination.ids)

    def test_archive_digest_and_reproducibility(self):
        archive = GUIDE / ARCHIVE
        expected, filename = (GUIDE / "SHA256SUMS.txt").read_text(encoding="ascii").split()
        self.assertEqual(filename, ARCHIVE)
        self.assertEqual(sha256(archive.read_bytes()).hexdigest(), expected)
        self.assertIn(expected, (GUIDE / "index.html").read_text(encoding="utf-8"))
        sources = GUIDE / "files"
        with ZipFile(archive) as bundle:
            self.assertIsNone(bundle.testzip())
            expected_paths = {f"single-cell-handoff/{path.relative_to(sources).as_posix()}" for path in source_paths(sources)}
            self.assertEqual(set(bundle.namelist()), expected_paths)
        with TemporaryDirectory() as tmp:
            rebuilt = Path(tmp)
            copytree(sources, rebuilt / "files")
            self.assertEqual(build(rebuilt), expected)
            self.assertEqual((rebuilt / ARCHIVE).read_bytes(), archive.read_bytes())

    def test_receipt_outcomes_and_source_fingerprints(self):
        examples = GUIDE / "files" / "examples"
        before = examples / "baseline"
        policy = examples / "allow-row-reorder.json"
        for case, metadata_changes, count_changes in (("matched", 0, 0), ("metadata-drift", 6, 0), ("counts-drift", 0, 4)):
            with self.subTest(case=case):
                after = examples / case
                md = json.loads((after / "metadata-receipt.json").read_bytes())
                counts = json.loads((after / "counts-receipt.json").read_bytes())
                self.assertEqual(md["counts"]["expected"], 1)
                self.assertEqual(md["counts"]["unexpected"], metadata_changes)
                self.assertIs(md["compatible"], metadata_changes == 0)
                self.assertEqual(counts["changedCount"], count_changes)
                self.assertEqual(counts["state"], "different" if count_changes else "equal")
                self.assertEqual(md["inputs"]["policySHA256"], sha256(policy.read_bytes()).hexdigest())
                for label, native, directory in (("before", "object.h5ad", before), ("after", "object.rds", after)):
                    self.assertEqual(md["inputs"][label]["snapshotSHA256"], sha256((directory / "metadata.json").read_bytes()).hexdigest())
                    self.assertEqual(md["inputs"][label]["nativeSHA256"], sha256((directory / native).read_bytes()).hexdigest())
                    side = "baseline" if label == "before" else "candidate"
                    manifest = json.loads((directory / "bundle.json").read_bytes())
                    for source, evidence in counts[side]["sources"].items():
                        self.assertEqual(evidence["sha256"], sha256((directory / manifest[source]).read_bytes()).hexdigest())

    def test_identical_observation_rosters_can_still_misalign_by_position(self):
        examples = GUIDE / "files" / "examples"
        metadata = (examples / "baseline" / "metadata.json").read_bytes()
        axis = (examples / "matched" / "observations.tsv").read_bytes()
        metadata_ids = [row["id"] for row in json.loads(metadata)["observations"]]
        axis_ids = axis.decode("utf-8").splitlines()
        self.assertEqual(set(metadata_ids), set(axis_ids))
        self.assertEqual(sum(left != right for left, right in zip(metadata_ids, axis_ids, strict=True)), 5)

        for binding, compatible in (("keyed", True), ("positional", False)):
            with self.subTest(binding=binding):
                report = json.loads((GUIDE / "binding" / f"{binding}.json").read_bytes())
                self.assertEqual(report["binding"], binding)
                self.assertIs(report["compatible"], compatible)
                self.assertEqual(report["inputs"]["metadata"]["snapshotSHA256"], sha256(metadata).hexdigest())
                self.assertEqual(report["inputs"]["axisSHA256"], sha256(axis).hexdigest())
                witness, = report["details"]
                self.assertEqual(witness["sharedPosition"], 1)
                self.assertEqual(witness["metadataObservation"], metadata_ids[0])
                self.assertEqual(witness["axisObservation"], axis_ids[0])
