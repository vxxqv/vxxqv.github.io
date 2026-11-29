# Handoff job summary

After the workflow has published both checks, run the renderer from the repository checkout.
It reads the status records and verifies that a reported pass or finding has a matching
receipt. The Markdown contains only check labels, outcomes, and the combined exit code.

```bash
python3 integrations/nextflow/handoff/summarize.py handoff-output
```

To append the same Markdown to the GitHub Actions job summary, add this step after
receipt collection and artifact upload. Use the directory where the workflow saved
its outputs. [GitHub Actions job summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary).

```yaml
- name: Summarize metadata and counts checks
  if: always()
  run: |
    python3 integrations/nextflow/handoff/summarize.py handoff-output \
      --output "$GITHUB_STEP_SUMMARY"
```

If a Snakemake run used `--binding keyed` or `--binding positional`, pass the same
option to the renderer. The table then includes the observation-axis check.

### Single-cell handoff

| Check | Outcome |
| --- | --- |
| Metadata | Passed |
| Counts | Findings |

Overall **Findings** (exit `1`).

Exit `0` means all requested checks passed. Exit `1` means at least one check completed
with findings. Exit `2` means a tool reported an error, evidence was missing or
inconsistent, or the requested summary file could not be written. Errors take
precedence over findings. The [Snakemake CI workflow](../../../.github/workflows/handoff-snakemake.yml)
uses this renderer for its six synthetic cases.
