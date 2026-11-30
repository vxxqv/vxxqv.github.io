"""Verify the guide links, reproducible ZIP, and receipt evidence offline."""

from collections import defaultdict
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from scripts.build_handoff_archive import ARCHIVE, build, source_paths


ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "guides" / "single-cell-handoff"
WORKFLOW_ARCHIVE = "single-cell-handoff-nextflow.crate.zip"
WORKFLOW_VALIDATION = "single-cell-handoff-nextflow.validation.json"


def labeled_example_counts(directory):
    """Read only the tiny integer coordinate fixtures shipped with this guide."""
    manifest = json.loads((directory / "bundle.json").read_bytes())
    features = (directory / manifest["features"]).read_text(encoding="utf-8").splitlines()
    observations = (directory / manifest["observations"]).read_text(encoding="utf-8").splitlines()
    lines = (directory / manifest["matrix"]).read_text(encoding="utf-8").splitlines()
    if lines[0] != "%%MatrixMarket matrix coordinate integer general":
        raise ValueError("expected an integer coordinate fixture")

    counts = defaultdict(int)
    transposed = manifest["orientation"] == "observation-by-feature"
    _, *entries = [line for line in lines[1:] if line and not line.startswith("%")]
    for line in entries:
        row, column, count = map(int, line.split())
        if transposed:
            row, column = column, row
        counts[features[row - 1], observations[column - 1]] += count
    return features, observations, counts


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
    def test_browser_replay_reproduces_the_archived_counts_and_order(self):
        html = (GUIDE / "index.html").read_text(encoding="utf-8")
        match = re.search(r'<script type="application/json" id="handoff-replay-data">(.*?)</script>', html, re.DOTALL)
        self.assertIsNotNone(match)
        replay = json.loads(match[1])
        examples = GUIDE / "files" / "examples"
        metadata = json.loads((examples / "baseline" / "metadata.json").read_bytes())
        self.assertEqual(replay["metadataOrder"], [obs["id"] for obs in metadata["observations"]])

        for name, expected in (("baseline", "source"), ("matched", "source"), ("counts-drift", "drift")):
            with self.subTest(export=name):
                features, observations, counts = labeled_example_counts(examples / name)
                self.assertCountEqual(replay["features"], features)
                self.assertCountEqual(replay["observations"], observations)
                if name != "baseline":
                    self.assertEqual(replay["observations"], observations)
                aligned = [[counts[feature, obs] for obs in replay["observations"]] for feature in replay["features"]]
                self.assertEqual(replay[expected], aligned)

        source, drift = replay["source"], replay["drift"]
        self.assertEqual(list(map(sum, source)), list(map(sum, drift)))
        self.assertEqual(list(map(sum, zip(*source))), list(map(sum, zip(*drift))))
        changed = sum(
            before != after
            for source_row, drift_row in zip(source, drift, strict=True)
            for before, after in zip(source_row, drift_row, strict=True)
        )
        self.assertEqual(changed, 4)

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

    def test_nextflow_download_matches_the_validation_report(self):
        page = LinkInventory()
        page.feed((GUIDE / "index.html").read_text(encoding="utf-8"))
        report = json.loads((GUIDE / WORKFLOW_VALIDATION).read_bytes())
        archive = GUIDE / WORKFLOW_ARCHIVE
        self.assertIn(WORKFLOW_ARCHIVE, page.downloads)
        self.assertIn(WORKFLOW_VALIDATION, page.links)
        self.assertIn(report["hostedVerification"]["run"], page.links)
        self.assertEqual(report["crate"], WORKFLOW_ARCHIVE)
        self.assertEqual(sha256(archive.read_bytes()).hexdigest(), report["sha256"])
        self.assertTrue(report["validation"]["workflowRequired"]["passed"])

        with ZipFile(archive) as bundle:
            self.assertIsNone(bundle.testzip())
            members = report["archiveFiles"]
            self.assertCountEqual(bundle.namelist(), [member["path"] for member in members])
            for member in members:
                with self.subTest(path=member["path"]):
                    contents = bundle.read(member["path"])
                    self.assertEqual(sha256(contents).hexdigest(), member["sha256"])
            graph = json.loads(bundle.read("ro-crate-metadata.json"))["@graph"]
            root = next(entity for entity in graph if entity["@id"] == "./")
            self.assertEqual(root["mainEntity"]["@id"], report["entryPoint"])
            self.assertIn("LICENSE", bundle.namelist())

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
