"""Show the metadata and counts gate outcomes in a small Markdown summary."""

import argparse
import json
from pathlib import Path
import sys

from run_check import BINDINGS, STATES, receipt_matches_status


CHECKS = {"metadata": "Metadata", "counts": "Counts"}
STATUS_FIELDS = {"check", "state", "exitCode", "toolExitCode"}
MAX_STATUS_BYTES = 4096


def unique_record(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate status field")
    return record


def check_code(output, name, binding=None):
    """Return a validated gate code without returning any published input values."""
    folder = output / name
    try:
        with (folder / "status.json").open("rb") as stream:
            contents = stream.read(MAX_STATUS_BYTES + 1)
        if len(contents) > MAX_STATUS_BYTES:
            return 2
        status = json.loads(contents, object_pairs_hook=unique_record)
        code = status["exitCode"]
        if type(code) is not int or code not in STATES:
            return 2
        if status["check"] != name or status["state"] != STATES[code]:
            return 2
        if code == 2:
            return 2
        expected_fields = STATUS_FIELDS
        if name == "axis":
            expected_fields = STATUS_FIELDS | {"binding"}
            if status.get("binding") != binding:
                return 2
        if status.keys() != expected_fields or type(status["toolExitCode"]) is not int:
            return 2
        if status["toolExitCode"] != code:
            return 2
        receipt = (folder / "receipt.json").read_bytes()
        return code if receipt_matches_status(name, receipt, code, binding) else 2
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        return 2


def summary(output, binding=None):
    checks = {**CHECKS, "axis": "Observation axis"} if binding else CHECKS
    codes = {name: check_code(output, name, binding) for name in checks}
    overall = max(codes.values())
    rows = [
        "### Single-cell handoff",
        "",
        "| Check | Outcome |",
        "| --- | --- |",
    ]
    rows.extend(f"| {label} | {STATES[codes[name]].title()} |" for name, label in checks.items())
    rows.extend(("", f"Overall **{STATES[overall].title()}** (exit `{overall}`).", ""))
    return "\n".join(rows), overall


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="published handoff output directory")
    parser.add_argument("--output", type=Path, help="append UTF-8 Markdown to this file")
    parser.add_argument("--binding", choices=BINDINGS, help="include the requested observation-axis check")
    args = parser.parse_args()

    rendered, code = summary(args.directory, args.binding)
    try:
        if args.output is None:
            print(rendered, end="")
        else:
            with args.output.open("a", encoding="utf-8", newline="\n") as stream:
                if stream.tell():
                    stream.write("\n\n")
                stream.write(rendered)
    except OSError:
        print("Could not write the handoff summary.", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
