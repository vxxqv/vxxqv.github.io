# Audit a single-cell handoff with Snakemake

Run independent metadata and count checks on a pair of exported handoff directories. Add an observation-axis check when a downstream step joins by IDs or attaches metadata by position. Snakemake saves each status and any valid receipt before the launcher returns the combined exit code.

## Install the tools

Use Linux and Python 3.12. In an active Python environment, install Snakemake 9.27.2 and the CellMeta Receipt 0.2.0 wheel, then put the Counts Matrix Receipt 0.3.0 executable on `PATH`. The [CI workflow](../../../.github/workflows/handoff-snakemake.yml) verifies the wheel and Linux executable archive by SHA-256 before installing them. [Snakemake installation](https://snakemake.readthedocs.io/en/v9.27.2/getting_started/installation.html) · [CellMeta Receipt 0.2.0](https://github.com/vxxqv/cellmeta-receipt/releases/tag/v0.2.0) · [Counts Matrix Receipt 0.3.0](https://github.com/vxxqv/counts-matrix-receipt/releases/tag/v0.3.0)

```bash
python -m pip install 'snakemake==9.27.2'
python -m pip install --no-deps ./cellmeta_receipt-0.2.0-py3-none-any.whl
```

## Run the example

From the portfolio checkout root, supply the baseline, candidate, policy, and a fresh output path whose parent already exists.

```bash
examples=guides/single-cell-handoff/files/examples
handoff=integrations/snakemake/handoff

python "$handoff/run.py" \
  --baseline "$examples/baseline" --candidate "$examples/matched" \
  --policy "$examples/allow-row-reorder.json" --output handoff-matched
```

For the observation-axis gate, repeat with `--binding keyed` or `--binding positional` and a new output path. This check compares the baseline `metadata.json` with the candidate `observations.tsv`, the two inputs used by the [guide's binding example](../../../guides/single-cell-handoff/index.html#observation-binding). Choose the option that describes the downstream operation.

| Synthetic scenario | Metadata | Counts | Axis | Gate exit |
| --- | --- | --- | --- | ---: |
| Matched export | Pass | Equal | Omitted | 0 |
| Metadata drift | Findings | Equal | Omitted | 1 |
| Count drift | Pass | Different | Omitted | 1 |
| Missing candidate matrix | Pass | Input error | Omitted | 2 |
| Matched export with keyed binding | Pass | Equal | Compatible | 0 |
| Matched export with positional binding | Pass | Equal | Reordered | 1 |

The output contains `metadata/status.json` and `counts/status.json`, plus `axis/status.json` when requested. Each check that exits `0` or `1` saves its `receipt.json` beside the status. The missing-matrix case keeps the metadata receipt and records the count input error. The gate returns `2` for invalid input or execution errors, `1` for findings, and `0` when all requested checks pass.

Use the [job summary renderer](../../nextflow/handoff/github-summary.md) to share just the check outcomes in CI. If you ran the observation-axis check, pass the same `--binding` value to the renderer.

## Reproduce all six outcomes

```bash
python integrations/snakemake/handoff/smoke.py --reports reviewed-handoff
```

The smoke check uses the committed synthetic exports. It compares the resulting JSON to the reviewed receipts and checks that running into an existing output path preserves the previous reports.

For your exports, each directory must contain `metadata.json`, `bundle.json`, and the matrix and axis files referenced by the bundle. With `--binding`, include the candidate count export's `observations.tsv`. The starter reads the exported files in place and writes each run's reports to a new directory. The checks describe the exported metadata, labeled counts, and optional join convention.
