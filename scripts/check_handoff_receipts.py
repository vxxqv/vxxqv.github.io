"""Run the pinned tools against the portfolio's reviewed synthetic receipts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


GUIDE = Path(__file__).resolve().parents[1] / "guides/single-cell-handoff"
EXAMPLES = GUIDE / "files" / "examples"
CASES = (("matched", 0, 0), ("metadata-drift", 1, 0), ("counts-drift", 0, 1))


def run(arguments, expected, label):
    result = subprocess.run(arguments, capture_output=True, timeout=45)
    if result.returncode != expected:
        raise ValueError(f"{label} exited {result.returncode}, expected {expected}")
    return result.stdout


def check_receipt(arguments, expected_exit, saved, label):
    observed = run(arguments, expected_exit, label)
    reviewed = saved.read_bytes()
    if json.dumps(json.loads(observed), sort_keys=True) != json.dumps(json.loads(reviewed), sort_keys=True):
        raise ValueError(f"{label} differs from the reviewed JSON")
    return reviewed


def replay(counts, output):
    cellmeta = [sys.executable, "-m", "cellmeta_receipt"]
    for command, version in ((cellmeta, b"cellmeta-receipt 0.2.0"), ([counts], b"v0.2.0")):
        observed = run([*command, "--version"], 0, "version check").strip()
        if observed != version:
            raise ValueError(f"expected tool version {version.decode()}")

    baseline = EXAMPLES / "baseline"
    policy = EXAMPLES / "allow-row-reorder.json"
    reviewed = {}
    for case, metadata_exit, counts_exit in CASES:
        candidate = EXAMPLES / case
        metadata_arguments = [*cellmeta, "check", baseline / "metadata.json", candidate / "metadata.json", "--policy", policy]
        counts_arguments = [counts, "compare", "--baseline", baseline / "bundle.json",
                            "--candidate", candidate / "bundle.json", "--format", "json"]
        reviewed[f"{case}-metadata-receipt.json"] = check_receipt(
            metadata_arguments, metadata_exit, candidate / "metadata-receipt.json", f"{case} metadata receipt"
        )
        reviewed[f"{case}-counts-receipt.json"] = check_receipt(
            counts_arguments, counts_exit, candidate / "counts-receipt.json", f"{case} count receipt"
        )
        print(f"{case}: CellMeta exit {metadata_exit}, Counts exit {counts_exit}, both receipts match")

    for binding, expected in (("keyed", 0), ("positional", 1)):
        arguments = [*cellmeta, "check-axis", baseline / "metadata.json",
                     EXAMPLES / "matched" / "observations.tsv", "--binding", binding]
        reviewed[f"axis-{binding}-receipt.json"] = check_receipt(
            arguments, expected, GUIDE / "binding" / f"{binding}.json", f"{binding} axis receipt"
        )
        print(f"{binding} binding: CellMeta exit {expected}, axis receipt matches")

    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
        for filename, contents in reviewed.items():
            (output / filename).write_bytes(contents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts-cli", required=True, type=Path, help="path to the v0.2.0 executable")
    parser.add_argument("--output", type=Path, help="new directory for the eight verified receipts")
    args = parser.parse_args()
    try:
        replay(args.counts_cli.resolve(), args.output)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Handoff replay failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
