from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest
from zipfile import ZipFile


GUIDE = Path(__file__).resolve().parents[1] / "guides/single-cell-handoff"
EXAMPLES = GUIDE / "files/examples"
ARCHIVE = "count-drift-process-run.zip"


class CapturedRunTest(unittest.TestCase):
    def test_live_workflow_crates_match_reviewed_results(self):
        directory = os.environ.get("HANDOFF_CRATE_TEST_DIR")
        if directory is None:
            self.skipTest("Build all three crates to test the observed workflow outputs.")
        for case, metadata_exit, counts_exit in (("matched", 0, 0), ("metadata-drift", 1, 0), ("counts-drift", 0, 1)):
            with self.subTest(case=case), ZipFile(Path(directory) / f"{case}.zip") as archive:
                observations = json.loads(archive.read("outputs/run.json"))
                self.assertEqual(observations["scenario"], case)
                self.assertEqual(observations["checks"]["metadata"]["exitCode"], metadata_exit)
                self.assertEqual(observations["checks"]["counts"]["exitCode"], counts_exit)
                for name in ("metadata", "counts"):
                    stored = EXAMPLES / case / f"{name}-receipt.json"
                    self.assertEqual(json.loads(archive.read(f"outputs/{name}-receipt.json")), json.loads(stored.read_bytes()))

    def test_archive_checksum_and_exact_export_membership(self):
        expected, filename = (GUIDE / "process-run-SHA256.txt").read_text(encoding="ascii").split()
        self.assertEqual(filename, ARCHIVE)
        self.assertEqual(sha256((GUIDE / ARCHIVE).read_bytes()).hexdigest(), expected)
        with ZipFile(GUIDE / ARCHIVE) as archive:
            expected_sources = {
                f"inputs/{side}/{name}": source / name
                for side, source in (("baseline", EXAMPLES / "baseline"), ("candidate", EXAMPLES / "counts-drift"))
                for name in ("bundle.json", "matrix.mtx", "features.tsv", "observations.tsv", "metadata.json")
            }
            expected_sources["inputs/policy.json"] = EXAMPLES / "allow-row-reorder.json"
            for member, source in expected_sources.items():
                self.assertEqual(archive.read(member), source.read_bytes(), member)
            checksums = dict(
                line.split("  ", 1)[::-1]
                for line in archive.read("SHA256SUMS.txt").decode("ascii").splitlines()
            )
            self.assertEqual(
                set(archive.namelist()),
                set(expected_sources) | {"REPLAY.md", "LICENSE", "ro-crate-metadata.json", "SHA256SUMS.txt",
                                         "outputs/run.json", "outputs/metadata-receipt.json", "outputs/counts-receipt.json"},
            )
            self.assertEqual(len(archive.namelist()), len(set(archive.namelist())))
            self.assertEqual(set(checksums), set(archive.namelist()) - {"SHA256SUMS.txt"})
            for member, digest in checksums.items():
                self.assertEqual(sha256(archive.read(member)).hexdigest(), digest, member)

    def test_manifest_links_software_inputs_and_observed_outputs(self):
        with ZipFile(GUIDE / ARCHIVE) as archive:
            document = json.loads(archive.read("ro-crate-metadata.json"))
            observations = json.loads(archive.read("outputs/run.json"))
            self.assertEqual(observations["scenario"], "counts-drift")
            graph = {entry["@id"]: entry for entry in document["@graph"]}
            self.assertEqual(len(graph), len(document["@graph"]))
            self.assertEqual(graph["./"]["conformsTo"]["@id"], "https://w3id.org/ro/wfrun/process/0.5")
            self.assertEqual({item["@id"] for item in graph["./"]["hasPart"]},
                             set(archive.namelist()) - {"ro-crate-metadata.json"})
            for name, exit_code in (("metadata", 0), ("counts", 1)):
                details = observations["checks"][name]
                entity = graph[f"#compare-{name}"]
                self.assertEqual(entity["actionStatus"], "http://schema.org/CompletedActionStatus")
                self.assertEqual(graph[entity["instrument"]["@id"]]["softwareVersion"], "0.2.0")
                self.assertEqual(details["exitCode"], exit_code)
                self.assertEqual(entity["startTime"], details["startedAt"])
                self.assertEqual(entity["endTime"], details["endedAt"])
                self.assertLessEqual(datetime.fromisoformat(entity["startTime"]), datetime.fromisoformat(entity["endTime"]))
                self.assertTrue(all(item["@id"] in archive.namelist() for item in entity["object"]))
                self.assertEqual(entity["result"]["@id"], f"outputs/{name}-receipt.json")
                self.assertEqual(
                    json.loads(archive.read(entity["result"]["@id"])),
                    json.loads((EXAMPLES / "counts-drift" / f"{name}-receipt.json").read_bytes()),
                )


if __name__ == "__main__":
    unittest.main()
