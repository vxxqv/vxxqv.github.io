"""Save Snakemake's independent receipts, then return the combined audit outcome."""

import argparse
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
RUNNER = HERE.parents[1] / "nextflow/handoff/run_check.py"
SNAKEMAKE = "9.27.2"


def run(args):
    if version("snakemake") != SNAKEMAKE:
        raise ValueError(f"Install Snakemake {SNAKEMAKE} in this Python environment")
    baseline, candidate, policy = (path.resolve() for path in (args.baseline, args.candidate, args.policy))
    if not baseline.is_dir() or not candidate.is_dir() or not policy.is_file():
        raise ValueError("Supply two exported directories and a metadata policy file")
    if args.cores < 1:
        raise ValueError("--cores must be positive")
    output = args.output.absolute()
    try:
        output.mkdir()
    except FileExistsError as error:
        raise ValueError("Use a new output directory for each handoff") from error
    with TemporaryDirectory(prefix="handoff-snakemake-") as workspace:
        configuration = Path(workspace) / "inputs.json"
        configuration.write_text(json.dumps({
            "baseline": baseline.as_posix(), "candidate": candidate.as_posix(),
            "policy": policy.as_posix(), "output": output.as_posix(), "binding": args.binding,
        }), encoding="utf-8")
        result = subprocess.run([
            sys.executable, "-m", "snakemake", "--snakefile", str(HERE / "Snakefile"),
            "--cores", str(args.cores), "--configfile", str(configuration),
        ], cwd=workspace)
        if result.returncode:
            print("Snakemake could not complete the handoff checks.", file=sys.stderr)
            return 2
    command = [sys.executable, str(RUNNER), "gate", str(output)]
    if args.binding:
        command += ["--binding", args.binding]
    return subprocess.run(command).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("baseline", "candidate", "policy", "output"):
        parser.add_argument(f"--{field}", type=Path, required=True)
    parser.add_argument("--binding", choices=("keyed", "positional"))
    parser.add_argument("--cores", type=int, default=2)
    args = parser.parse_args()
    try:
        return run(args)
    except PackageNotFoundError:
        print(f"Install Snakemake {SNAKEMAKE} in this Python environment.", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"Handoff: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
