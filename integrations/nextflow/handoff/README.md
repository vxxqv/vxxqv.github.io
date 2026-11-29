# Audit a single-cell handoff with Nextflow

Run CellMeta Receipt and Counts Matrix Receipt in separate tasks against the same exported
handoff. Nextflow copies the two results to disk before the gate evaluates either one.
A metadata change leaves the count receipt available, and a count change leaves the
metadata receipt available.

## Run the checked-in examples

Use Linux with Bash, Java 21, [Nextflow 26.10.7](https://github.com/nextflow-io/nextflow/releases/tag/v26.10.7),
and Python 3.11 or newer. Install [CellMeta Receipt v0.2.0](https://github.com/vxxqv/cellmeta-receipt/releases/tag/v0.2.0)
in the active Python environment and put the executable from
[Counts Matrix Receipt v0.3.0](https://github.com/vxxqv/counts-matrix-receipt/releases/tag/v0.3.0)
on `PATH`. The tasks check both versions. The [CI workflow](../../../.github/workflows/handoff-nextflow.yml)
pins the Linux releases by SHA-256.

From the portfolio checkout root, run:

```bash
examples=guides/single-cell-handoff/files/examples
handoff=integrations/nextflow/handoff

nextflow run "$handoff/main.nf" -output-dir handoff-matched \
  --baseline "$examples/baseline" --candidate "$examples/matched" \
  --policy "$examples/allow-row-reorder.json" &&
  python3 "$handoff/run_check.py" gate handoff-matched
```

Repeat with `metadata-drift` or `counts-drift` and a new output directory for each run.
The paired fixtures were exported from the synthetic AnnData and SingleCellExperiment
objects documented in the [single-cell handoff guide](../../../guides/single-cell-handoff/index.html).
This workflow reads only the exports.

| Candidate | Metadata | Counts | Gate exit |
| --- | --- | --- | --- |
| `matched` | Passes with the declared row-reorder policy | Equal | 0 |
| `metadata-drift` | Unexpected metadata changes | Equal | 1 |
| `counts-drift` | Passes with the declared row-reorder policy | Changed | 1 |
| Copy of `matched` with a missing candidate matrix | Passes | Input error | 2 |

The output has `metadata/status.json` and `counts/status.json`. Each successful
comparison in the tool's own sense, including a comparison that detects differences,
also produces a `receipt.json` in the same subdirectory. An input error leaves its
status and the other task's valid receipt. Nextflow exits successfully after publishing
ordinary tool outcomes. The final `gate` command prints both checks and returns the
combined status. A Nextflow staging or execution failure also stops the chained command.

For a compact Markdown report of the two checks, use the [GitHub Actions job summary](github-summary.md).

## Use your own exports

Put `metadata.json`, `bundle.json`, and the matrix and axis files referenced by the bundle
in each export directory. Supply a reviewed CellMeta policy file. The tasks stage the
directories without re-exporting native objects. The gate covers typed metadata compatibility
and labeled matrix values. If a downstream step joins observations by position, run the
guide's separate observation-axis binding check before relying on the handoff.
