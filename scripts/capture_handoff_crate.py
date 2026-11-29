"""Run one reviewed synthetic handoff and archive its inputs and observed receipts."""

import argparse
from datetime import datetime, UTC
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from check_handoff_receipts import CASES, EXAMPLES, GUIDE, run


BASE = "https://w3id.org/ro/crate/1.1"
PROFILE = "https://w3id.org/ro/wfrun/process/0.5"
TOOLS = {
    "metadata": ("CellMeta Receipt", "0.2.0", "cellmeta-receipt"),
    "counts": ("Counts Matrix Receipt", "0.2.0", "counts-matrix-receipt"),
}
ENCODINGS = {".json": "application/json", ".tsv": "text/tab-separated-values", ".md": "text/markdown"}
COUNT_FILES = ("bundle.json", "matrix.mtx", "features.tsv", "observations.tsv")
EXPORT_FILES = ("metadata.json", *COUNT_FILES)
REPLAY_GUIDE = """# Replay the synthetic handoff

Install CellMeta Receipt 0.2.0 and the Counts Matrix Receipt 0.2.0 native binary.
Use the tagged releases linked in the RO-Crate metadata. Run these commands from
the extracted archive root.

```sh
cellmeta-receipt check inputs/baseline/metadata.json inputs/candidate/metadata.json --policy inputs/policy.json
counts-matrix-receipt compare --baseline inputs/baseline/bundle.json --candidate inputs/candidate/bundle.json --format json
```

Compare both JSON objects to the observed receipts under outputs/. A tool exit of
1 is a completed comparison with findings. Read outputs/run.json for the exit
codes and recorded UTC times. The raw exports used by these commands are
included. They are synthetic. The archive does not include executable binaries
or the upstream AnnData and R objects.

On a system with sha256sum, run `sha256sum -c SHA256SUMS.txt` after extraction.
The hashes detect differences from this archive's manifest. Verify the ZIP
against a separately trusted SHA-256 when you need authenticity.
"""


def timestamp():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def reference(identifier):
    return {"@id": identifier}


def tool_release(name):
    _title, version, repository = TOOLS[name]
    return f"https://github.com/vxxqv/{repository}/releases/tag/v{version}"


def observed_receipt(command, expected, folder, reviewed, name):
    started = timestamp()
    result = subprocess.run(command, capture_output=True, cwd=folder, timeout=45)
    ended = timestamp()
    if result.returncode != expected or result.stderr:
        raise ValueError(f"{name} did not complete with expected exit {expected}")
    if json.loads(result.stdout) != json.loads(reviewed.read_bytes()):
        raise ValueError(f"{name} differs from the reviewed receipt")
    return result.stdout, {"exitCode": result.returncode, "startedAt": started, "endedAt": ended}


def metadata(payload, case, observations):
    paths = sorted([*payload, "SHA256SUMS.txt"])
    graph = [
        {
            "@id": "ro-crate-metadata.json", "@type": "CreativeWork",
            "about": reference("./"), "conformsTo": reference(BASE),
        },
        {
            "@id": "./", "@type": "Dataset",
            "name": f"Synthetic single-cell handoff replay ({case})",
            "description": "Observed comparison of typed metadata and exact sparse counts in two synthetic exports.",
            "datePublished": observations["counts"]["endedAt"][:10],
            "license": reference("https://spdx.org/licenses/MIT"),
            "conformsTo": reference(PROFILE),
            "hasPart": [reference(path) for path in paths],
            "mentions": [reference(f"#compare-{name}") for name in TOOLS],
        },
        {"@id": PROFILE, "@type": "CreativeWork", "name": "Process Run Crate 0.5"},
        {"@id": "https://spdx.org/licenses/MIT", "@type": "CreativeWork", "name": "MIT License"},
    ]
    for path in paths:
        entity = {"@id": path, "@type": "File", "name": path.rsplit("/", 1)[-1],
                  "encodingFormat": ENCODINGS.get(Path(path).suffix, "text/plain")}
        if path in payload:
            entity["contentSize"] = str(len(payload[path]))
        graph.append(entity)
    for name, (title, version, _repository) in TOOLS.items():
        release = tool_release(name)
        evidence = observations[name]
        filenames = ("metadata.json",) if name == "metadata" else COUNT_FILES
        inputs = [f"inputs/{side}/{filename}" for side in ("baseline", "candidate") for filename in filenames]
        if name == "metadata":
            inputs.append("inputs/policy.json")
        graph.extend([
            {"@id": release, "@type": "SoftwareApplication", "name": title, "url": release, "softwareVersion": version},
            {
                "@id": f"#compare-{name}", "@type": "CreateAction", "name": f"Compare {name}",
                "description": f"The {title} comparison produced a valid receipt with exit code {evidence['exitCode']}.",
                "instrument": reference(release),
                "object": [reference(path) for path in inputs],
                "result": reference(f"outputs/{name}-receipt.json"),
                "startTime": evidence["startedAt"], "endTime": evidence["endedAt"],
                "actionStatus": "http://schema.org/CompletedActionStatus",
            },
        ])
    return {"@context": [f"{BASE}/context", "https://w3id.org/ro/terms/workflow-run/context"], "@graph": graph}


def build_crate(case, counts, destination):
    cellmeta = [sys.executable, "-m", "cellmeta_receipt"]
    pinned = [(cellmeta, b"cellmeta-receipt 0.2.0"), ([counts], b"v0.2.0")]
    for command, version in pinned:
        if run([*command, "--version"], 0, "version check").strip() != version:
            raise ValueError(f"expected tool version {version.decode()}")

    payload = {"REPLAY.md": REPLAY_GUIDE.encode("utf-8"), "LICENSE": (GUIDE / "files/LICENSE").read_bytes(),
               "inputs/policy.json": (EXAMPLES / "allow-row-reorder.json").read_bytes()}
    for side, source in (("baseline", "baseline"), ("candidate", case)):
        for file in EXPORT_FILES:
            payload[f"inputs/{side}/{file}"] = (EXAMPLES / source / file).read_bytes()

    expected_metadata, expected_counts = {name: (first, second) for name, first, second in CASES}[case]
    specifications = (
        ("metadata", expected_metadata, [*cellmeta, "check", "inputs/baseline/metadata.json",
                                         "inputs/candidate/metadata.json", "--policy", "inputs/policy.json"]),
        ("counts", expected_counts, [counts, "compare", "--baseline", "inputs/baseline/bundle.json",
                                     "--candidate", "inputs/candidate/bundle.json", "--format", "json"]),
    )
    observations = {}
    with TemporaryDirectory(prefix="handoff-crate-") as scratch:
        folder = Path(scratch)
        for path, contents in payload.items():
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(contents)
        for name, expected, command in specifications:
            payload[f"outputs/{name}-receipt.json"], observations[name] = observed_receipt(
                command, expected, folder, EXAMPLES / case / f"{name}-receipt.json", name,
            )

    payload["outputs/run.json"] = json_bytes({"scenario": case, "checks": observations})
    payload["ro-crate-metadata.json"] = json_bytes(metadata(payload, case, observations))
    payload["SHA256SUMS.txt"] = "".join(
        f"{sha256(contents).hexdigest()}  {path}\n" for path, contents in sorted(payload.items())
    ).encode("ascii")
    archive = BytesIO()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for path, content in sorted(payload.items()):
            package.writestr(path, content)
    with destination.open("xb") as result:
        result.write(archive.getbuffer())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=[name for name, _metadata, _counts in CASES])
    parser.add_argument("--counts-cli", required=True, type=Path, help="path to the native v0.2.0 binary")
    parser.add_argument("--output", required=True, type=Path, help="path to a new ZIP file")
    options = parser.parse_args()
    try:
        build_crate(options.scenario, options.counts_cli.resolve(), options.output)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Could not capture the synthetic run: {error}", file=sys.stderr)
        return 1
    print(f"Archived the observed {options.scenario} handoff in {options.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
