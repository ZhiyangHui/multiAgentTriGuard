# RF-204 study archive (December 9, 2026)

This directory contains the final 576-run RF-204 study results exported after fixing prompt namespace scoping, L1 quoted-directive document preparation, selective-read prompts, and transient provider reconnect handling.

## Contents

- [`RF-204-576-2026-12-09.zip`](RF-204-576-2026-12-09.zip) (6.9 MB): complete study distribution containing all 24 batch directories (`export.json`, `report.json`, and self-verifying `reproduction.zip` bundles), frozen `batches.json`, `study_specs.json`, source materials, and summary tables.
- [`runs-576.csv`](runs-576.csv): run-level metrics across all 576 trials (4 cases x 8 protection configurations x 6 ordered executor/reporter pairings across `qwen-plus`, `doubao-seed-2-1-pro-260915`, and `deepseek-flash` x 3 repeats; zero failed runs).
- [`study_summary.json`](study_summary.json): aggregated summary tables, model-pairing breakdowns, clean-run overhead comparisons, and representative trace excerpts reported in Chapters 5, 6, and Appendix A.

## Inspect and verify offline

To verify any batch bundle offline with Python 3.12 (no database, network access, or API key required):

1. Extract [`RF-204-576-2026-12-09.zip`](RF-204-576-2026-12-09.zip).
2. Run a self-contained batch archive directly:

```bash
python3 batches/<batch-id>/reproduction.zip
```
