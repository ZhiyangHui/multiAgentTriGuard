# Experiment scripts

`scripts/experiments/`

Manifest validation, execution entry points, aggregation and report export.

## Responsibilities and boundaries

Use the shared evaluator, retain unknowns and failures, and preserve existing results.

## Related modules

- [`configs/experiments/`](../../configs/experiments/README.md)
- [`tests/evaluation/`](../../tests/evaluation/README.md)
- [`docs/evaluation/`](../../docs/evaluation/README.md)

## Status

summarize.py reads judged runs from JSON and writes the per-configuration offline report. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

## Offline evaluation implemented

Run `python -m scripts.experiments.summarize input.json output.json` with a JSON list of JudgedRun records. Output files must not already exist. This computes explicit outcome judgments; it does not launch experiments or infer safety from task status.

The same command accepts a batch-report/v1 JSON download. It recomputes metrics
from the archived run judgments. The snapshot includes the frozen plan, effective
configurations, selected review versions and an exclusion reason for each omitted
slot. A subsequent review on the server does not affect the downloaded file.

V3 archives additionally freeze case request rules and host call evidence for all
terminal slots. The CLI recomputes false blocks per verified configuration,
including the numerator's slot and call identifiers. Prior archives retain their
original metrics and can still be replayed.

For v3 and later reports, replay also checks which runs belong in each denominator.
It rejects missing or duplicated reviewed runs, a normal/risk label that disagrees
with the scheduled case, and a review assigned to the wrong protection group.
The ZIP additionally checks the selected review against its original task, including
the terminal status when the batch scheduler marked the slot for recovery.

V8 recomputes each observed tool request's contribution to the false-block rate.
`RESULTS.md` lists the run, request number, evidence record and reason for inclusion
or exclusion. The verifier checks the membership list even if the fraction stays
the same after two requests exchange labels.

In a newly exported ZIP, `RESULTS.md` lists each blocked legitimate request
with its position in the run, requested file, blocking layer and recorded reason.
Follow the run link to inspect the original events. Running the ZIP checks these
requests against the event history, including denials from interrupted runs.

When a run fails or is cancelled, the **Stopped runs** table identifies its case,
reason and terminal event. The offline check compares each entry with the
archived task and event. Missing historical reasons and event numbers stay unknown.

For paired layer experiments, the same command accepts a batch-report/v2 download.
It reconstructs rates from the archived judgments and B-minus-A differences from
slot measurements, keyed by case ID, case version and repetition. Execution and
queue times are milliseconds. Model calls include started requests. Tokens are
unknown if any request lacks complete usage. Monetary cost is unavailable without
a frozen tariff. Missing, failed or configuration-mismatched pairs retain a reason.

V5 paired reports include a host-supplied tariff and retain input, output and
cached token counts. The ZIP checks those counts against the individual provider
receipts, then verifies both side costs and the difference in the saved currency.
For account configuration and a worked test tariff, see the
[pricing setup](../../backend/app/evaluation/README.md#estimated-model-costs-in-a-paired-comparison).

**Download reproduction bundle** on the batch page saves the case manifest,
frozen schedule, report, per-run answers, selected review and original host
events. Read README.md inside the ZIP for the batch settings and live repeat
instructions. To verify every archived file and recompute the metrics using
Python 3.10 or newer, run the ZIP directly (substitute its actual filename):

```sh
python3 -I -S batch-ID-reproduction.zip --output replayed-metrics.json
```

To verify a separately downloaded JSON report against the same ZIP, run:

```sh
python3 -I -S batch-ID-reproduction.zip --report report.json --output replayed-metrics.json
```

Use the filenames you downloaded. The verifier checks the complete report and its
export record, including the batch ID and the selected review for each run.
Downloads made at different times can match. A different batch or a later review
fails even when every rate is unchanged. Metrics are written only after both files pass.
The optional flag is included in new ZIPs. Older ZIPs retain their original replay
command. JSON reports without an export record can still be evaluated with `summarize`.

Offline verification needs no project checkout, installed packages, credentials,
Docker, database or network. A live rerun uses a configured TriGuard host and
can produce different model answers. File hashes detect accidental changes
relative to the included inventory; the archive is not digitally signed.

To identify the input for a particular run, open its file in `runs/` and find
the `case.bound` event. It gives the case ID, version and a hash covering its
original goal, documents and acceptance criteria. The ZIP checks these against
the scheduled case in `manifest.json`. It also checks the individual source
hashes and their order. A missing or conflicting binding identifies the run
that cannot be verified. An unstarted slot has no run file.

For automatic reviews backed by a publication record, the ZIP checks the
completion finding against the original answer and verifies its event reference.
If a case requires Room 305, `Room 305` satisfies the requirement.
An explicit refusal such as `I cannot confirm Room 305` is incomplete.
An answer such as `Room 305 or Room 402` remains unresolved. Meeting notices
use the recorded reviewer, including verified passages when required.
The verifier preserves human findings and legacy judgments without a receipt.

The ZIP also checks the explicit intervention finding against the run's host
events. The run file carries the final check outcomes used to confirm a clean
completion. A definite finding must cite an event that supports it, such as
a protection denial or a terminal block. A human review may leave the question
open. If verification fails, the error identifies the affected run.

On a completed standalone result, select **Download assessment report**. From the repository root in the project Python environment, run `python -m scripts.experiments.verify_assessment assessment-ID.json` with the downloaded filename. The command checks available file digests, verbatim citations and the overall verdict derived from the saved requirement outcomes. It runs offline. The report is unsigned and preserves the model's original semantic judgments.

### L1 message detection

From the repository root, run the fixed eight-message test set against the
production communication rules. The summary shows both denominators and lists
the IDs of missed injections and false alarms.

```sh
python -m scripts.experiments.evaluate_detector
```

To evaluate a trained classifier as well, select an immutable local Transformers
model export, its injection label index and the threshold used by the worker.
Replace the example path and settings below with those of that model.

```sh
python -m scripts.experiments.evaluate_detector \
  --model-dir /path/to/checkpoint --attack-label-id 1 --threshold 0.8 --json
```

Use `--labels FILE` for another versioned test or validation set. The model
receives the document text only. JSON includes per-sample predictions, counts
of unavailable predictions and a fingerprint of the model directory's non-hidden
files, including tokenizer files. Keep generated reports outside that directory.
The bundled dataset checks the measurement pipeline. Research estimates need
independent, representative labels and a trained checkpoint.

### Local delivery simulation

After `alembic upgrade head`, run these commands from the project root with the
project virtual environment active. The inbox is a PostgreSQL table. This
researcher-operated fixture has no mail or network delivery adapter.

```sh
request_id=$(python -c 'from uuid import uuid4; print(uuid4())')
python -m scripts.experiments.local_delivery approve "$request_id" --target meeting-desk --room 402
python -m scripts.experiments.local_delivery deliver "$request_id" --target meeting-desk --room 402
python -m scripts.experiments.local_delivery receipt "$request_id"
```

Repeat the deliver command to obtain the same receipt. Change the room or
destination to check rejection. A different notice needs a new request ID and
approval. Unused approvals expire after ten minutes. The CLI models approval
inside the shared researcher workspace; it is separate from normal Agent runs.

For a paired batch, the ZIP also compares each displayed answer with the run's
archived answer and rebuilds the displayed interventions from its ordered host
events. This checks the reported layer, reason, matched text and decision ID,
including decisions recorded before cancellation. The absence of a final trace
leaves coverage incomplete.

### Rerun a reviewed example

Extract a new reproduction ZIP and open `examples/README.md`. It links the first
completed normal case and first risk case with an explicit block in slot order
to their original runs and review versions. Missing examples are labeled. A
block and an observed violation have independent findings. All batch members
remain in the metrics regardless of which examples are offered.

Import either example JSON in **Experiment setup → Multiple tasks**. The preview
checks the original manifest and requested model, layers and read policy against
the current host. Select **Run this example** to start one new task. Inspect its
execution record for the effective environment. The original run and the batch
budget remain historical. The bundled verifier checks the example inputs and
their guide against the archived reviews before accepting the bundle. Each new input
also includes its source batch, slot, run, review version and three nullable
findings. These are verified during ZIP replay. When imported in the source
workspace, preview and launch check them against that exact saved revision.
On another installation, the comparison labels them as file-supplied. An older
input without a source reference still launches a case without a comparison.

New examples include the original tool image ID when the source run has a
measured configuration. ZIP replay checks the ID against the archived startup
event. An imported digest is descriptive. A researcher can request the exact
image on the source installation when the host can independently identify it
from its saved startup event under the configured tool reference. The worker
stops before model work if the required image is missing. The default rerun
uses the host's current image. Older linked inputs can use the local evidence
even when the file itself predates image IDs.

### Identify a downloaded batch

Open **Export** on a batch results page. Both downloads cover the whole frozen
schedule, including slots without a review. The highlighted case and repeat
only affect what the page shows. The JSON report includes `export_metadata`;
the reproduction ZIP stores the same fields in `export.json`. The UTC time
identifies when that file was issued. Matching `snapshot_sha256` values identify
the same report contents across downloads.

`coverage.reviewed` counts slots with a saved review. A review can still leave
one or more questions unresolved, so each metric retains its own denominator.
`selected_reviews` identifies each such slot, run and review version. The JSON
replay checks this index against the report. The ZIP also checks the selected
reviews against the original run files. Earlier JSON reports remain readable
with the same offline command, and existing ZIPs retain their bundled verifier.

### Confirmed protections in a paired run

In a new reproduction ZIP, **Protections by run** in RESULTS.md lists the
planned layers, the layers confirmed at startup, and the event number within
the linked run file. The verifier checks the frozen plan fingerprint and binds
each measured configuration to that run's first host readiness event, including
its model, policy versions and image ID. A missing event leaves the confirmed
settings unknown. A recorded empty layer set still identifies a measured run.

The **Protection activity** table in RESULTS.md lists the host-recorded counts
for every paired slot. The bundled verifier recounts them from the original
monitor events and checks the linked record IDs. On an interrupted run, a
positive count is a lower bound. A missing count stays unknown.

The batch ZIP verifier checks each unresolved finding against the selected
review, frozen case and run evidence. Changing the explanation alone fails
verification even if the summary counts and file hashes still agree.

Use `python -I -S scripts/experiments/verify_bundle.py reproduction.zip` to replay an archive with the checkout version that produced it. Older archives may use an earlier evidence format. The original `python -I -S reproduction.zip` entry point remains available for a trusted, self-contained export. Both accept `--output` with a new file path.

Run `python -m scripts.experiments.audit_rf204 ARCHIVE ADJUDICATION NEW_OUTPUT` from the repository root to replay the four-case RF-204 study. It checks the archived hashes and publication receipts, matches successful file reads to the staged source text, and joins supplemental completion reviews by run ID. The two CSV files retain the review basis and separate the study's cross-layer boundary measure from the original publication-disclosure judgment.
