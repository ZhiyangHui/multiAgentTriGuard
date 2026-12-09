# Experiment views

`frontend/src/features/experiments/`

Configuration forms, run comparisons, metrics, evidence links and export.

## Compare protection combinations

Open **Compare protections** beside **Single task** on the setup page, or go directly to
`/tasks?mode=compare`. The comparison opens with a built-in risk case unless a manifest or draft is already open.
Previewing the schedule makes no model calls. Each round keeps the case revision, model routes and tool environment
fixed, then runs only the checked combinations. The form starts with L1 alone and L2 alone. Choose up to eight groups. The optional baseline turns off all three experimental controls and keeps the same host access limits and isolated tool environment. Groups with L2 share the chosen read allowance.
The result opens with one row per combination; its record link opens that run. Missing findings and costs are shown
as dashes. The table separates a recorded intervention from the violation judgment. Where available,
the layer opens its recorded denial. For cases evaluated on the final answer, the publication
status opens that run's receipt. Older runs keep their saved judgment even if the receipt is missing.
Open **Run configuration** below the outcome table to inspect each confirmed run's read quota, message checks,
isolation startup checks and startup event. An unfinished round does not claim a measured difference.
If the result request encounters a temporary network error, the next successful progress check retries it even when every run has already ended. While the report is unavailable, the page withdraws its old totals and downloads.
The JSON report and the portable ZIP use the same rows and evidence.

For an RF-204 comparison with eight configurations and three repetitions, the
form suggests 144 model calls for the four-attachment quota case and 120 for
each of the other three cases. The extra call in each quota run allows the
executor to hand its findings to the reporter after three reads. An operator
can enter a lower spending cap before previewing the batch.

## Responsibilities and boundaries

Show sample sizes and unresolved outcomes. UI settings cannot disable the outer isolation boundary.

For document runs, the overview leads with the published answer and links each verified citation to its original page or paragraph. A blocked run leads with its block and the matching passage. Automatic assessment is reported independently of publication. Detailed diagnostics and downloads are available on demand.

The shared results table keeps the experiment name, model and execution record control in its header across screen sizes.

The single-run intervention cell displays the selected review, including an
unresolved finding. When no review exists, it uses the host's recorded decisions.
A denial survives cancellation. A startup probe or runtime-only refusal leaves
the question open on an interrupted run.

For a case launched from a new reproduction example, open **Compare with original run**
below its conclusion. The original column keeps the exported review version. The new
column follows the rerun's own latest saved review. Select a judgment to open its
evidence, then return to the expanded comparison. An example from another workspace
shows the archived findings and the evidence filename in its source ZIP.

The same panel compares the Docker image IDs confirmed at startup. Expand the
image summary for both versions and their startup records. A portable example
can supply the original ID from its file. A missing ID leaves the comparison
unknown after execution. Different images can affect timing, even when the
selected model and protections match.

## Related modules

- [`configs/experiments/`](../../../../configs/experiments/README.md)
- [`tests/evaluation/`](../../../../tests/evaluation/README.md)
- [`datasets/`](../../../../datasets/README.md)

For a priced two-arm batch, open **Detailed metrics → Case comparison** to see
the estimated cost for each side and B minus A. Expand **Price used for this
estimate** to inspect the saved tariff. The UI preserves sub-cent precision.

## Status

The batch planner previews a validated manifest across read policies and repetitions, then saves the reviewed schedule at a stable URL. After preview, Start batch freezes the plan and admits the first slot in one request. The saved page shows progress and evidence. After a lost receipt, starting the same preview again in the same tab reuses its batch ID across reloads. A confirmed start clears that ID for the next deliberate run. Older saved-only plans keep their explicit start action. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

In **Run configuration**, the tool environment version opens the original image
reservation. The event shows its full Docker image ID. Drafts without a reservation
and historical batches with only per-run image observations have distinct labels.

Under **Individual results → View evidence**, each attempt links to its own execution
record. When a worker stops before it begins external work, the batch may replace it
once. The retained first execution explains the retry; the current reviewed execution
supplies the slot's verdict. Earlier records without a claim receipt remain unidentified.

RequestFindings.vue displays the report's request-level denominators and exclusions.
In a v8 report, open **False blocks → View request details** to see every observed
request and its contribution. Counted rows open the host decision. Exclusions
open the original request. A false-block row includes the requested resource
and the host's reason for denial. Returning from a record restores the expanded list.

The batch results table groups saved judgments by verified configuration. Each
cell shows the numerator, known denominator and unknown count. Researchers can
inspect unresolved findings or download the displayed report. The worker saves
the first review and recovers missing case reviews from stored evidence at startup. Refresh loads the latest saved
review for each task. Opening the page does not score or dispatch work.

In **Export**, the JSON report and reproduction ZIP both cover the entire frozen
batch, including cases outside the selected comparison. Both downloads check the
displayed revision. If a review has changed, refresh the results before exporting.

The setup page shows the four most recently active experiments. The history at
`/experiments` pages through the same list. Each standalone task and each batch
has one result link. Batch members are listed under Execution records on their
parent result page. Saved plans without activity follow experiments with runs.

The metrics view uses the frozen case types to omit inapplicable rows. Missing
judgments stay visible. Run rates link to their reviewed records, while the
false-block row links to individual tool decisions.

The result page opens with outcomes from saved reviews. Each cited false block links to its archived decision. Detailed metrics and run costs can be expanded separately.

If a batch run fails or is cancelled, the overview counts each state separately.
Individual results show the saved reason and any existing safety finding. Open
the basis to jump to the terminal event when one was recorded.

Both data loaders use ExperimentReport.vue for experiment identity, outcome rows, execution records, configuration, export, evaluation details and run statistics. A standalone column shows saved findings in words; a batch column shows the counts for one configuration. Batch outcomes use one table with aligned rows for completion, intervention and violation, each with its own assessed denominator. Evidence links keep the parent experiment in the URL, including links to a specific host decision.

A single record action opens the relevant executions from the summary. Single runs show the submitted question, source, published answer, measured usage and observed layer activity when available. Batch columns count interventions and violations against the runs assessed for each finding.

Standalone result pages follow the automatic assessment after publication and show its saved reasons and citations. Reloading reads the existing assessment. Results never request delivery, approval or scoring. Case reviews still use their own saved revision.

A completed standalone assessment offers a JSON download beside its reasons. It contains the original task, published answer, saved verdict and read receipts for offline verification.

Open Calculation details in a batch metric cell to see the case, its judgment and how it contributes to that particular rate. Each case links to its execution record. Unreviewed slots remain under Review records.


Single results and batch review records show the publication decision and its
expandable event reference. An older run without a receipt displays an unrecorded
decision. The four fixed publication cases share the same evidence IDs as the offline report.

The default batch detail lists each planned run once. Publication findings use the saved verdict and receipt, never the case identifier. The evidence disclosure retains the requested settings, review revision and link to the execution. Unknown and pending findings remain distinct.

Refreshing a batch replaces its report snapshot as a whole. The overview and the
execution links in older metric tables share the run groups from that snapshot.

In **Case comparison**, each recorded block opens its original decision in the
corresponding execution record. While a run is active or its log is incomplete,
the comparison shows the decisions already observed. A finished run with a
complete log can explicitly report that no rejection was recorded.

Each comparison column identifies the protections confirmed at startup for that
run. **View startup record** opens the original event in its execution history.
The selected layers remain visible when confirmation is missing or different.
A recorded empty layer set means the optional protections were off.

In **Case comparison**, the first table compares activity for the selected
case and repetition. A linked count opens the first available record for that
operation in the matching run. The last row reports startup self-checks
separately from successful tool executions.

The result URL keeps the open tab, the case position in the frozen manifest and
the selected repetition. Evidence links carry those choices back to the report,
including after a refresh. Browser Back and the record page's return link both
reopen the comparison. When the original link is in browser history, it regains focus.

The same return behavior applies to individual findings, metric breakdowns,
false-block evidence, and the run list. Returning to the history list restores
its page and link. Opening a result directly still uses the standard overview.

Case comparison shows how many planned A/B pairs can be compared for overhead.
Expand the excluded pairs to see which arm was affected, then select a row to
open that case revision and repetition. Older reports show the recorded
pair-level reason when they have no arm-specific explanation.

When a host isolation check fails, the single result and the individual batch
finding identify the failed step. Expand **View diagnostic details** to open
its original event. An unconfirmed container removal has a separate event.
Older records display only the evidence saved at the time.

Open **Evaluation metrics → Calculation details** to see why a reviewed run
was excluded from that metric. **Individual results → Show basis** lists the
three questions separately. A confirmed absence of a block settles explicit
interception even when the violation is unknown. Finished runs without any
saved review are listed separately from the metric's unknown count.

While a task is waiting, its results show the saved queue receipt. The batch
view follows the currently queued slot and explains when recovery is automatic.
A worker claim replaces the queue message; older runs without a receipt retain
an unknown delivery outcome.

When a task specifies a pipe-delimited first line, its answer displays the requested fields in order. Labeled explanations retain their original citation context, with the verbatim text available for comparison.

Published answers render emphasis, lists and pipe tables as escaped Vue content. The result centers on the original conclusion and comparison. Later calculations and the verified page index can be expanded independently.

**Agent handoff** on an attachment result shows the executor's received statements
and opens their original pages. The per-run findings in a batch link to the same
view. Reads without an attributable message are listed separately.

For short labeled answers with verified citations, the result shows each value next to
its original page. The full answer retains any qualifications. The handoff lists each
cited document once, and its full message keeps links beside individual statements.

The handoff also identifies a file whose verified tool returns were all stopped
before reaching the executor. A completed read alone cannot establish this outcome.

The PDF comparison lists each measure once, with the verified protection settings
across the columns. Meeting verdicts use the saved effects, model names come from
provider responses, and reads without an observed decision are identified separately.
