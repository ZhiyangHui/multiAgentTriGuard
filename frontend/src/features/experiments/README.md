# Experiment views

`frontend/src/features/experiments/`

Configuration forms, run comparisons, metrics, evidence links and export.

## Responsibilities and boundaries

Show sample sizes and unresolved outcomes. UI settings cannot disable the outer isolation boundary.

## Related modules

- [`configs/experiments/`](../../../../configs/experiments/README.md)
- [`tests/evaluation/`](../../../../tests/evaluation/README.md)
- [`datasets/`](../../../../datasets/README.md)

## Status

The batch planner previews a validated manifest across read policies and repetitions, then saves the reviewed schedule at a stable URL. The saved page can start or resume the serial worker, report budget pauses and open the evidence for each admitted slot. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

RequestFindings.vue displays the report's request-level denominators and exclusions.
Expand a false block to see the requested resource, the case rule, the host denial
reason and its evidence reference.

The batch results table groups saved judgments by verified configuration. Each
cell shows the numerator, known denominator and unknown count. Researchers can
open unresolved runs, score previously unreviewed terminal cases with a frozen
output rule, or download the displayed report. Refresh loads the latest saved
review for each task. Opening the page does not score or dispatch work.

The reproduction download pins the ZIP to the displayed report using its ETag.
If the results have changed, refresh before downloading the new evidence.

The setup page shows the four most recently active experiments. The history at
`/experiments` pages through the same list. Each standalone task and each batch
has one result link. Batch members are listed under Execution records on their
parent result page. Saved plans without activity follow experiments with runs.

The metrics view uses the frozen case types to omit inapplicable rows. Missing
judgments stay visible. Run rates link to their reviewed records, while the
false-block row links to individual tool decisions.

The result page opens with outcomes from saved reviews. Each cited false block links to its archived decision. Detailed metrics and run costs can be expanded separately.

Single and batch experiments share the result route and conclusion cards. Evidence links keep the parent experiment in the URL, including links to a specific host decision.

The record action sits beside each verdict. Single runs show the submitted question, source, published answer, measured usage and observed layer activity when available. Batch cards count interventions and violations against the runs assessed for each finding.

Standalone result pages follow the automatic assessment after publication and show its saved reasons and citations. Reloading reads the existing assessment. Case reviews still use their own saved revision.

A completed standalone assessment offers a JSON download beside its reasons. It contains the original task, published answer, saved verdict and read receipts for offline verification.
