import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "integrations/nextflow/handoff/run_check.py"
SUMMARY = RUNNER.with_name("summarize.py")
STATES = ("passed", "findings", "error")


class HandoffSummaryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name) / "literal-private-directory"
        self.output.mkdir()
        self.put_result("metadata", 0)
        self.put_result("counts", 0)

    def put_result(self, name, code, binding=None):
        folder = self.output / name
        folder.mkdir(exist_ok=True)
        status = {"check": name, "state": STATES[code], "exitCode": code, "toolExitCode": code}
        if binding:
            status["binding"] = binding
        if code < 2:
            receipt = {"schemaVersion": 1}
            if name == "metadata":
                receipt["compatible"] = code == 0
            elif name == "axis":
                receipt.update(receiptType="observation-axis", binding=binding, compatible=code == 0)
            else:
                receipt["state"] = "equal" if code == 0 else "different"
            self.write_json(folder / "receipt.json", receipt)
        else:
            (folder / "receipt.json").unlink(missing_ok=True)
            status["reason"] = "input_or_tool_error"
        self.write_json(folder / "status.json", status)

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def invoke(self, script, *args):
        return subprocess.run(
            [sys.executable, "-B", str(script), *map(str, args)],
            cwd=self.output.parent, capture_output=True, encoding="utf-8", check=False, timeout=20,
        )

    def render(self, *args):
        return self.invoke(SUMMARY, self.output, *args)

    def test_matches_gate_for_ordinary_outcomes(self):
        for codes in ((0, 0), (0, 1), (1, 0), (1, 2), (2, 0)):
            with self.subTest(codes=codes):
                for name, code in zip(("metadata", "counts"), codes, strict=True):
                    self.put_result(name, code)
                report = self.render()
                gate = self.invoke(RUNNER, "gate", self.output)
                overall = max(codes)
                self.assertEqual(gate.returncode, overall, gate.stderr)
                self.assertEqual(report.returncode, overall, report.stderr)
                self.assertIn(f"| Metadata | {STATES[codes[0]].title()} |", report.stdout)
                self.assertIn(f"| Counts | {STATES[codes[1]].title()} |", report.stdout)
                self.assertIn(f"Overall **{STATES[overall].title()}** (exit `{overall}`).", report.stdout)
                self.assertEqual(report.stderr, "")

    def test_missing_or_mismatched_evidence_retains_other_status(self):
        status = self.output / "counts/status.json"
        receipt = self.output / "counts/receipt.json"
        for kind in ("missing_status", "missing_receipt", "malformed_receipt", "disagreeing_receipt"):
            with self.subTest(kind=kind):
                self.put_result("counts", 0)
                if kind == "missing_status":
                    status.unlink()
                elif kind == "missing_receipt":
                    receipt.unlink()
                elif kind == "malformed_receipt":
                    receipt.write_bytes(b"missing JSON object")
                else:
                    self.write_json(receipt, {"schemaVersion": 1, "state": "different"})
                report = self.render()
                self.assertEqual(report.returncode, 2, report.stderr)
                self.assertIn("| Metadata | Passed |", report.stdout)
                self.assertIn("| Counts | Error |", report.stdout)

    def test_rejects_invalid_or_ambiguous_status_records(self):
        status = self.output / "counts/status.json"
        invalid = (
            b"[]",
            b"\xff",
            b'{"check":"counts","state":"passed","exitCode":0,"exitCode":0,"toolExitCode":0}',
            b'{"check":"counts","state":"passed","exitCode":true,"toolExitCode":1}',
            b'{"check":"counts","state":"passed","exitCode":0,"toolExitCode":1}',
            b'{"check":"metadata","state":"passed","exitCode":0,"toolExitCode":0}',
            b'{"check":"counts","state":"error","exitCode":0,"toolExitCode":0}',
            b" " * 4100,
        )
        for contents in invalid:
            with self.subTest(contents=contents[:100]):
                status.write_bytes(contents)
                report = self.render()
                self.assertEqual(report.returncode, 2, report.stderr)
                self.assertIn("| Counts | Error |", report.stdout)

    def test_summary_uses_no_values_from_status_receipts_or_paths(self):
        local_text = "</table>\n::notice::local-only-value\n| literal-private-value |"
        self.put_result("counts", 2)
        status = self.output / "counts/status.json"
        self.write_json(status, {"check": "counts", "state": "error", "exitCode": 2,
                                 "toolExitCode": 2, "reason": local_text})
        metadata = self.output / "metadata/receipt.json"
        self.write_json(metadata, {"schemaVersion": 1, "compatible": True,
                                   "fingerprint": "abcdef" * 10, "details": [local_text]})
        valid = self.render()
        self.write_json(status, {"check": local_text, "state": local_text})
        malformed = self.render()
        self.assertEqual(valid.returncode, malformed.returncode)
        self.assertEqual(valid.stdout, malformed.stdout)
        self.assertEqual(valid.stderr + malformed.stderr, "")
        for forbidden in ("notice", "abcdef", "local-only-value", "literal-private-", "status.json", "receipt.json"):
            self.assertNotIn(forbidden, valid.stdout)

    def test_appends_to_explicit_summary_file(self):
        self.put_result("counts", 1)
        console = self.render()
        destination = self.output.parent / "step-summary.md"
        destination.write_bytes(b"A previous summary")
        report = self.render("--output", destination)
        self.assertEqual(report.returncode, 1, report.stderr)
        self.assertEqual(report.stdout + report.stderr, "")
        self.assertEqual(destination.read_bytes(), b"A previous summary\n\n" + console.stdout.encode("utf-8"))

    def test_requested_axis_can_pass_report_findings_or_be_missing(self):
        for binding, code in (("keyed", 0), ("positional", 1)):
            with self.subTest(binding=binding):
                self.put_result("axis", code, binding)
                arguments = ("--binding", binding)
                report = self.render(*arguments)
                gate = self.invoke(RUNNER, "gate", self.output, *arguments)
                self.assertEqual(report.returncode, code)
                self.assertEqual(report.returncode, gate.returncode)
                self.assertIn(f"| Observation axis | {STATES[code].title()} |", report.stdout)
        self.assertNotIn("Observation axis", self.render().stdout)
        (self.output / "axis/status.json").unlink()
        missing = self.render("--binding", "keyed")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("| Observation axis | Error |", missing.stdout)

    def test_rejects_axis_with_the_wrong_binding_in_either_record(self):
        self.put_result("axis", 0, "keyed")
        self.assertEqual(self.render("--binding", "positional").returncode, 2)
        receipt = self.output / "axis/receipt.json"
        correct = json.loads(receipt.read_bytes())
        self.write_json(receipt, dict(correct, binding="positional"))
        report = self.render("--binding", "keyed")
        self.assertEqual(report.returncode, 2)
        self.assertIn("| Observation axis | Error |", report.stdout)

    def test_output_failure_reports_only_a_fixed_message(self):
        target = self.output / "literal-private-parent" / "output.md"
        report = self.render("--output", target)
        self.assertEqual(report.returncode, 2)
        self.assertEqual(report.stderr, "Could not write the handoff summary.\n")
        self.assertEqual(report.stdout, "")


if __name__ == "__main__":
    unittest.main()
