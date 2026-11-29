"""Run one receipt task or gate the checks after both have published."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


CELLMETA = ([sys.executable, "-m", "cellmeta_receipt"], b"cellmeta-receipt 0.2.0")
COMMANDS = {"metadata": CELLMETA, "counts": (["counts-matrix-receipt"], b"v0.3.0"), "axis": CELLMETA}
BASE_CHECKS = ("metadata", "counts")
BINDINGS = ("keyed", "positional")
STATES = {0: "passed", 1: "findings", 2: "error"}


def check_arguments(name, baseline, candidate, policy, binding):
    if name == "metadata":
        return ["check", baseline / "metadata.json", candidate / "metadata.json", "--policy", policy]
    if name == "counts":
        return ["compare", "--baseline", baseline / "bundle.json", "--candidate", candidate / "bundle.json",
                "--format", "json"]
    return ["check-axis", baseline / "metadata.json", candidate / "observations.tsv", "--binding", binding]


def receipt_matches_status(name, contents, code, binding=None):
    try:
        receipt = json.loads(contents)
    except (ValueError, UnicodeError):
        return False
    if not isinstance(receipt, dict) or receipt.get("schemaVersion") != 1:
        return False
    if name == "axis":
        return (receipt.get("receiptType") == "observation-axis" and receipt.get("binding") == binding
                and receipt.get("compatible") is (code == 0))
    if name == "metadata":
        return receipt.get("compatible") is (code == 0)
    return receipt.get("state") == ("equal" if code == 0 else "different")


def run_check(name, baseline, candidate, policy, folder, binding=None):
    folder.mkdir()
    command, pinned_version = COMMANDS[name]
    arguments = check_arguments(name, baseline, candidate, policy, binding)
    code = 2
    reason = "tool_unavailable"
    tool_exit = None
    receipt = None
    try:
        version = subprocess.run([*command, "--version"], capture_output=True)
        if version.returncode != 0 or version.stdout.strip() != pinned_version:
            reason = "release_version_check_failed"
        else:
            result = subprocess.run([*command, *arguments], capture_output=True)
            tool_exit = result.returncode
            if tool_exit in (0, 1) and receipt_matches_status(name, result.stdout, tool_exit, binding):
                receipt = result.stdout
                code = tool_exit
                reason = None
            elif tool_exit in (0, 1):
                reason = "invalid_receipt"
            elif tool_exit == 2:
                reason = "input_or_tool_error"
            else:
                reason = "unexpected_exit"
            if result.stderr:
                sys.stderr.buffer.write(result.stderr)
    except OSError as error:
        print(f"{name}: {error}", file=sys.stderr)
    if receipt is not None:
        (folder / "receipt.json").write_bytes(receipt)
    status = {"check": name, "state": STATES[code], "exitCode": code, "toolExitCode": tool_exit}
    if name == "axis":
        status["binding"] = binding
    if reason:
        status["reason"] = reason
    (folder / "status.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    # Workflow engines retain the evidence before callers apply the gate.
    return 0


def gate(output, binding=None):
    codes = []
    checks = (*BASE_CHECKS, "axis") if binding else BASE_CHECKS
    for name in checks:
        folder = output / name
        try:
            status = json.loads((folder / "status.json").read_bytes())
            code = status["exitCode"]
            if type(code) is not int or code not in STATES or status["check"] != name:
                raise ValueError("invalid status")
            if status["state"] != STATES[code]:
                raise ValueError("inconsistent state")
            if name == "axis" and status.get("binding") != binding:
                raise ValueError("status disagrees with requested binding")
            if code < 2 and not receipt_matches_status(name, (folder / "receipt.json").read_bytes(), code, binding):
                raise ValueError("receipt disagrees with exit status")
        except (OSError, ValueError, KeyError, TypeError):
            print(f"{name}: error (missing or invalid published output)")
            code = 2
        else:
            suffix = f" ({status.get('reason', 'unknown_error')})" if code == 2 else ""
            print(f"{name}: {STATES[code]}{suffix}")
        codes.append(code)
    return max(codes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in COMMANDS:
        check = commands.add_parser(name)
        check.add_argument("--baseline", type=Path, default=Path("baseline"))
        check.add_argument("--candidate", type=Path, default=Path("candidate"))
        check.add_argument("--output", type=Path, default=Path(name))
        check.add_argument("--policy", type=Path, default=Path("policy.json"))
        if name == "axis":
            check.add_argument("--binding", choices=BINDINGS, required=True)
    gate_command = commands.add_parser("gate")
    gate_command.add_argument("output", type=Path)
    gate_command.add_argument("--binding", choices=BINDINGS)
    args = parser.parse_args()
    if args.action == "gate":
        return gate(args.output, args.binding)
    return run_check(args.action, args.baseline, args.candidate, args.policy, args.output,
                     getattr(args, "binding", None))


if __name__ == "__main__":
    raise SystemExit(main())
