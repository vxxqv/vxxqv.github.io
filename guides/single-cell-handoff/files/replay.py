"""Generate the shared fixture and verify all three pairs with both receipt CLIs."""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import sys

import anndata as ad
import numpy as np
import pandas as pd
from scipy.io import mmread, mmwrite
from scipy.sparse import coo_array, csr_matrix


HERE = Path(__file__).resolve().parent
FEATURE_IDS = ["001", "F-001", "F-empty"]
OBSERVATION_IDS = ["O-B", "O-D", "O-C", "O-A", "O-empty"]
CASES = ("matched", "metadata-drift", "counts-drift")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def write_lines(path, values):
    path.write_text("\n".join(values) + "\n", encoding="utf-8", newline="\n")


def call(arguments, expected=0):
    run = subprocess.run(arguments, capture_output=True, timeout=120)
    if run.returncode != expected:
        error = run.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"{arguments[0]} exited {run.returncode}, expected {expected}\n{error}")
    return run.stdout


def write_baseline(root):
    target = root / "baseline"
    target.mkdir()
    rows = [1, 0, 2, 0, 1, 0, 1, 0]
    columns = [2, 1, 4, 3, 0, 1, 1, 0]
    counts = np.array([8, 2, 0, 3, 5, 4, 2, 1], dtype=np.int64)
    raw = coo_array((counts, (rows, columns)), shape=(3, 5))
    expected = np.array([[1, 6, 0, 3, 0], [5, 2, 8, 0, 0], [0, 0, 0, 0, 0]])
    mmwrite(target / "matrix.mtx", raw, field="integer", symmetry="general")
    reloaded = mmread(target / "matrix.mtx")
    assert reloaded.nnz == 8
    np.testing.assert_array_equal(reloaded.toarray(), expected)
    write_lines(target / "features.tsv", FEATURE_IDS)
    write_lines(target / "observations.tsv", OBSERVATION_IDS)

    obs = pd.DataFrame({
        "donor_code": pd.array(["001", "010", "002", "001", "003"], dtype="string"),
        "review": pd.array(["NA", pd.NA, "", "reviewed", "late"], dtype="string"),
        "grade": pd.Categorical(["low", "high", "high", None, "middle"],
                                categories=["low", "middle", "high", "unused"], ordered=True),
        "accepted": pd.array([True, False, pd.NA, True, False], dtype="boolean"),
    }, index=pd.Index(OBSERVATION_IDS))
    var = pd.DataFrame(index=pd.Index(FEATURE_IDS))
    with ad.settings.override(allow_write_nullable_strings=True):
        ad.AnnData(X=csr_matrix(raw.T), obs=obs, var=var).write_h5ad(
            target / "object.h5ad", convert_strings_to_categoricals=False
        )
    stored = ad.read_h5ad(target / "object.h5ad")
    pd.testing.assert_frame_equal(stored.obs, obs)
    assert stored.var_names.tolist() == FEATURE_IDS
    np.testing.assert_array_equal(stored.X.toarray(), expected.T)


def manifest(directory, orientation):
    path = directory / "bundle.json"
    write_json(path, {"matrix": "matrix.mtx", "features": "features.tsv",
                      "observations": "observations.tsv", "orientation": orientation})
    return path


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_provenance(directory, receipt, metadata_receipt, side):
    filenames = {"matrix": "matrix.mtx", "features": "features.tsv", "observations": "observations.tsv"}
    for kind, filename in filenames.items():
        assert sha_file(directory / filename) == receipt[side]["sources"][kind]["sha256"]
    native = directory / ("object.h5ad" if side == "baseline" else "object.rds")
    path = directory / "metadata.json"
    snapshot = json.loads(path.read_bytes())
    typed_hashes = metadata_receipt["inputs"]["before" if side == "baseline" else "after"]
    assert sha_file(native) == snapshot["source"]["sha256"] == typed_hashes["nativeSHA256"]
    assert sha_file(path) == typed_hashes["snapshotSHA256"]
    assert (directory / "observations.tsv").read_text(encoding="utf-8").splitlines() == [
        row["id"] for row in snapshot["observations"]
    ]


def compare_all(root, counts_exe):
    baseline = root / "baseline"
    before_manifest = manifest(baseline, "feature-by-observation")
    policy = root / "allow-row-reorder.json"
    write_json(policy, {"schemaVersion": 1, "allowRowReorder": True})
    results = {}
    for case in CASES:
        candidate = root / case
        after_manifest = manifest(candidate, "observation-by-feature")
        meta_exit, counts_exit = int(case == "metadata-drift"), int(case == "counts-drift")
        meta_bytes = call([sys.executable, "-m", "cellmeta_receipt", "check", baseline / "metadata.json",
                           candidate / "metadata.json", "--policy", policy], expected=meta_exit)
        count_bytes = call([counts_exe, "compare", "--baseline", before_manifest, "--candidate",
                            after_manifest, "--format", "json"], expected=counts_exit)
        meta, counts = json.loads(meta_bytes), json.loads(count_bytes)
        assert meta["compatible"] is (meta_exit == 0)
        assert meta["counts"]["expected"] == 1
        assert meta["counts"]["unexpected"] == (6 if meta_exit else 0)
        assert counts["changedCount"] == (4 if counts_exit else 0)
        assert counts["state"] == ("different" if counts_exit else "equal")
        assert counts["axes"]["features"]["orderChanged"] and counts["axes"]["observations"]["orderChanged"]
        assert (counts["baseline"]["semanticSha256"] == counts["candidate"]["semanticSha256"]) == (counts_exit == 0)
        if meta_exit:
            for name in ("matrix.mtx", "features.tsv", "observations.tsv"):
                assert sha_file(candidate / name) == sha_file(root / "matched" / name)
            assert any(record.get("observation") == "O-B" and record.get("column") == "donor_code"
                       and record["before"]["value"] == "001" and record["after"]["value"] == "1"
                       for record in meta["details"])
        if counts_exit:
            assert [(change["featureId"], change["observationId"], change["baseline"], change["candidate"])
                    for change in counts["changes"]] == [
                ("001", "O-B", "1", "2"), ("001", "O-D", "6", "5"),
                ("F-001", "O-B", "5", "4"), ("F-001", "O-D", "2", "3"),
            ]
        assert_provenance(baseline, counts, meta, "baseline")
        assert_provenance(candidate, counts, meta, "candidate")
        assert sha_file(policy) == meta["inputs"]["policySHA256"]
        (candidate / "metadata-receipt.json").write_bytes(meta_bytes.replace(b"\r\n", b"\n"))
        (candidate / "counts-receipt.json").write_bytes(count_bytes)
        results[case] = {"cellmetaExit": meta_exit, "countsExit": counts_exit,
                         "expectedMetadataChanges": meta["counts"]["expected"],
                         "unexpectedMetadataChanges": meta["counts"]["unexpected"],
                         "changedCounts": counts["changedCount"]}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cellmeta-source", required=True, type=Path, help="CellMeta Receipt source checkout")
    parser.add_argument("--counts-cli", required=True, type=Path, help="Counts Matrix Receipt executable path")
    parser.add_argument("--rscript", default="Rscript", help="Rscript executable name or path")
    parser.add_argument("--output", default=Path("replay"), type=Path, help="new output directory")
    args = parser.parse_args()
    if not __debug__:
        parser.error("run without -O so the fixture assertions remain active")
    root = args.output.resolve()
    integrations = args.cellmeta_source.resolve() / "integrations"
    counts_cli = args.counts_cli.resolve()
    root.mkdir(parents=True, exist_ok=False)
    write_baseline(root)
    before = call([sys.executable, integrations / "export_h5ad_obs.py", root / "baseline/object.h5ad"])
    (root / "baseline/metadata.json").write_bytes(before.replace(b"\r\n", b"\n"))
    call([args.rscript, "--vanilla", HERE / "export-candidates.R", root, integrations / "export_r_obs.R"])
    results = compare_all(root, counts_cli)
    write_json(root / "results.json", {"cases": results, "verifiedEnvironment": {
        "Python": platform.python_version(),
        "pythonPackages": {name: version(name) for name in ("anndata", "h5py", "numpy", "pandas", "scipy")},
        "rPackages": json.loads((root / "r-versions.json").read_bytes()),
        "cellmetaCli": call([sys.executable, "-m", "cellmeta_receipt", "--version"]).decode().strip(),
        "countsCli": call([counts_cli, "--version"]).decode().strip(),
    }})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
