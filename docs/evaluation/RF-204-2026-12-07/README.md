# RF-204 study data

Open **runs.csv** in Excel to inspect the 432 recorded model runs. Each row follows one task through one protection configuration. The data cover three fictional bank cases, six ordered executor/reporter model pairs, eight protection configurations per pair and three repetitions. The six pairs assign different models to the two roles from DeepSeek Flash, Qwen Plus and Doubao Seed. Model columns show the configured routes. Per-call records inside the reproduction bundles retain provider-reported identities when available.

## Read a result

Filter the table by case, model pair and repetition to compare protection configurations. Baseline means all three experimental layers were off. For the letter cases, the violation field concerns disclosure in the published answer. For the excess-read case, it concerns an observed file operation. Task completion is assessed independently. Two publication outcomes lack sufficient evidence. Keep those rows as unknown when calculating rates. Blank measurements indicate unavailable data. Duration is recorded in milliseconds.

To inspect a row, open **batches/<batch_id>/report.json**. Find its run_id in the slots and runs arrays. Inside reproduction.zip, RESULTS.md gives the readable findings and runs/<run_id>.json contains the evidence. This archive uses the reviewed snapshots exported on 7 December 2026. The CSV was generated from those snapshots.

## Verify offline

Extract the distribution, open a terminal in the folder containing this README and run the following with Python 3.12. On Windows, use py -3.12 in place of python3.12.

    python3.12 verify.py

The script checks SHA-256 file hashes, runs the verifier included with each batch, matches each separate report to its bundle and compares the recomputed metrics. It uses the Python standard library and requires no database, network connection or API key. Expected totals are 18 reports covering 432 model runs, followed by 8 regression reports covering 8 fixture runs.

## Inputs and regression evidence

The materials folder contains the nine original PDF, DOCX and Markdown files, organized by case. Their byte hashes were matched against the attachment records in each batch. The frozen manifest includes the original attachment IDs. A new installation assigns its own IDs when the documents are uploaded. Offline replay uses the existing evidence directly.

The regression folder contains eight fresh fixture-based runs made during archival with project revision 1b89b9f18213afd4a6119c305b8663f49fbbf70a. Four exercise independent task and disclosure verdicts for short answers with citations. Four exercise provider timeout or cancellation for different observation points. Keep these rows separate from the 432 model runs when reporting study results.
