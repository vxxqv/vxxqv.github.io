"""Replay the synthetic cases against the pinned releases."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[2] / "guides/single-cell-handoff/files/examples"
CASES = {
    "matched": (0, 0),
    "metadata-drift": (1, 0),
    "counts-drift": (0, 1),
    "invalid": (0, 2),
}


def read_json(path):
    return json.loads(path.read_bytes())


def run(command, cwd, expected=0):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=120)
    if result.returncode != expected:
        raise RuntimeError(f"Expected exit {expected}, got {result.returncode}:\n{result.stdout}{result.stderr}")
    return result.stdout


def copy_exports(source, destination):
    destination.mkdir()
    for name in ("metadata.json", "bundle.json", "matrix.mtx", "features.tsv", "observations.tsv"):
        shutil.copyfile(source / name, destination / name)


def replay(root, case, expected, args):
    staged = root / f"staging [{case}]"
    staged.mkdir()
    baseline = staged / "baseline"
    candidate = staged / "candidate"
    reviewed = EXAMPLES / ("matched" if case == "invalid" else case)
    copy_exports(EXAMPLES / "baseline", baseline)
    copy_exports(reviewed, candidate)
    policy = staged / "policy.json"
    shutil.copyfile(EXAMPLES / "allow-row-reorder.json", policy)
    if case == "invalid":
        manifest = candidate / "bundle.json"
        bundle = read_json(manifest)
        bundle["matrix"] = "missing-matrix.mtx"
        manifest.write_text(json.dumps(bundle), encoding="utf-8")

    runner = [sys.executable, str(HERE / "run_check.py")]
    if args.task_only:
        for check in ("metadata", "counts"):
            run([*runner, check], staged)
        output = staged
    else:
        output = root / f"published {case}"
        run([
            args.nextflow, "run", str(HERE / "main.nf"),
            "-work-dir", str(root / f"work {case}"), "-output-dir", str(output),
            "--baseline", str(baseline), "--candidate", str(candidate), "--policy", str(policy),
        ], root)

    summary = run([*runner, "gate", str(output)], root, max(expected))
    for check, code in zip(("metadata", "counts"), expected, strict=True):
        status = read_json(output / check / "status.json")
        assert status["check"] == check and status["exitCode"] == code == status["toolExitCode"], status
        assert f"{check}: {status['state']}" in summary, summary
        receipt = output / check / "receipt.json"
        if code == 2:
            assert status["reason"] == "input_or_tool_error", status
            assert not receipt.exists()
        else:
            assert read_json(receipt) == read_json(reviewed / f"{check}-receipt.json"), check
    print(f"{case}: metadata {expected[0]}, counts {expected[1]}, gate {max(expected)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nextflow", default="nextflow")
    parser.add_argument("--task-only", action="store_true", help="Run task commands without Nextflow")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="handoff-nextflow-") as directory:
        for case, expected in CASES.items():
            replay(Path(directory), case, expected, args)


if __name__ == "__main__":
    main()
