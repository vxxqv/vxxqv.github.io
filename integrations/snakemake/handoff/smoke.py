"""Check all synthetic handoff outcomes against their reviewed receipts."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
GUIDE = HERE.parents[2] / "guides/single-cell-handoff"
EXAMPLES = GUIDE / "files/examples"
RUNNER = HERE.parents[1] / "nextflow/handoff/run_check.py"
SUMMARY = RUNNER.with_name("summarize.py")
EXPORT_FILES = ("metadata.json", "bundle.json", "matrix.mtx", "features.tsv", "observations.tsv")
CASES = (
    ("matched", "matched", {"metadata": 0, "counts": 0}, None),
    ("metadata-drift", "metadata-drift", {"metadata": 1, "counts": 0}, None),
    ("counts-drift", "counts-drift", {"metadata": 0, "counts": 1}, None),
    ("missing-matrix", "matched", {"metadata": 0, "counts": 2}, None),
    ("keyed", "matched", {"metadata": 0, "counts": 0, "axis": 0}, "keyed"),
    ("positional", "matched", {"metadata": 0, "counts": 0, "axis": 1}, "positional"),
)


def read_json(path):
    return json.loads(path.read_bytes())


def execute(arguments, expected):
    result = subprocess.run([sys.executable, *arguments], capture_output=True, text=True, timeout=120)
    if result.returncode != expected:
        raise RuntimeError(f"Expected exit {expected}, got {result.returncode}.\n{result.stdout}{result.stderr}")
    return result.stdout


def copy_export(source, destination):
    destination.mkdir()
    for name in EXPORT_FILES:
        shutil.copyfile(source / name, destination / name)


def replay(root, case, candidate_name, expected, binding, task_only):
    work = root / f"case [{case}]"
    work.mkdir()
    baseline, candidate, output = (work / name for name in ("baseline export", "candidate export", "review files"))
    reviewed = EXAMPLES / candidate_name
    copy_export(EXAMPLES / "baseline", baseline)
    copy_export(reviewed, candidate)
    if case == "missing-matrix":
        (candidate / "matrix.mtx").unlink()
    inputs = ["--baseline", baseline, "--candidate", candidate, "--policy", EXAMPLES / "allow-row-reorder.json"]
    binding_option = ["--binding", binding] if binding else []
    if task_only:
        output.mkdir()
        for check in expected:
            action = [RUNNER, check, *inputs, "--output", output / check]
            execute(action + (binding_option if check == "axis" else []), 0)
        result = execute([RUNNER, "gate", output, *binding_option], max(expected.values()))
    else:
        action = [HERE / "run.py", *inputs, "--output", output, *binding_option]
        result = execute(action, max(expected.values()))
        if case == "matched":
            proof_bytes = (output / "metadata/receipt.json").read_bytes()
            execute(action, 2)
            assert (output / "metadata/receipt.json").read_bytes() == proof_bytes

    for check, exit_code in expected.items():
        status = read_json(output / check / "status.json")
        assert status["check"] == check and status["exitCode"] == exit_code == status["toolExitCode"], status
        assert f"{check}: {status['state']}" in result, result
        receipt = output / check / "receipt.json"
        if exit_code == 2:
            assert status["reason"] == "input_or_tool_error" and not receipt.exists(), status
        else:
            snapshot = (GUIDE / "binding" / f"{binding}.json" if check == "axis"
                        else reviewed / f"{check}-receipt.json")
            assert read_json(receipt) == read_json(snapshot), check
    print(f"{case}: {', '.join(f'{check} {code}' for check, code in expected.items())}; gate {max(expected.values())}")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-only", action="store_true", help="Check the underlying tasks without Snakemake")
    parser.add_argument("--reports", type=Path, help="new directory to retain the reviewed JSON files")
    parser.add_argument("--job-summary", type=Path, help="append synthetic case outcomes to a Markdown file")
    args = parser.parse_args()
    if args.reports:
        args.reports.mkdir()
    with TemporaryDirectory(prefix="handoff-qa-") as directory:
        for case in CASES:
            output = replay(Path(directory), *case, args.task_only)
            if args.job_summary:
                label, _, expected, binding = case
                with args.job_summary.open("a", encoding="utf-8", newline="\n") as summary:
                    summary.write(f"\n\n## {label}\n\n")
                options = ["--binding", binding] if binding else []
                execute([SUMMARY, output, "--output", args.job_summary, *options], max(expected.values()))
            if args.reports:
                shutil.copytree(output, args.reports / case[0], ignore=shutil.ignore_patterns(".snakemake_timestamp"))


if __name__ == "__main__":
    main()
