# Run reports

`frontend/src/features/runs/`

Event timelines, agent activity, layer evidence, progress, errors and reconnect state.

## Responsibilities and boundaries

Distinguish attempted actions, host intervention and observed violations. Render missing evidence explicitly.

Terminal case runs save their first evidence-based review automatically. At startup, the worker
recovers older unreviewed cases from their stored evidence. Both views only read saved findings.
Unknown findings stay explicit, and later manual revisions remain authoritative.

For an unreviewed run, the execution record can still identify a host denial
saved before cancellation. Runtime containment and startup probes are excluded
from this protection finding.

Standalone runs keep the three overview cards. Task completion comes from the saved assessment.
The attack card counts message checks that flagged risk; the defense card uses recorded host decisions.
Detector failures and missing evidence cannot establish a negative result.

The execution record opens on layer evidence. The overview also exposes the three saved findings. When a blocked
run has an L1 denial with a recorded match, the overview quotes that passage
and links to the layer evidence. Review editing stays collapsed while reading.

The layer selector sits beside the event list on desktop and above it on mobile. Routine events expand on demand. Failed, denied and directly linked events open with their evidence visible.

The timeline names each assessment stage in the selected language, including on historical runs.
A saved assessment can report an unmet requirement. In the overview, the input and output cards
share a height when side by side and use their own content height when stacked.

**Review and metrics** opens with measurements for the selected run. Below them, each of the six
core metrics has one card containing its result and an expandable formula. Standalone tasks
show satisfied requirements without assigning themselves a sample class. Labeled case
runs show the latest review's numerators and eligible denominators from the same
evaluator as the offline report. Tool false blocks count eligible requests with known
outcomes. Runtime overhead requires a comparison; the measured duration is shown separately.

## Related modules

- [`frontend/src/api/`](../../api/README.md)
- [`backend/app/api/events/`](../../../../backend/app/api/events/README.md)

The report reads the persisted monitoring snapshot or live monitor.record events. L1 shows observed matches, L2 shows role, path and policy, and L3 shows verified settings, probes, actual reads and cleanup. Earlier runs retain unknowns.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

The report distinguishes the requested read policy from verified readiness. A final
snapshot from an active layer can establish zero operations. Partial streams show
observed counts, and absent evidence remains unknown. L3 startup probes are counted
separately from tool execution.

The report page owns the selected tab and review state. `useRunStream.ts` reads the task and resumes live events from the last accepted sequence. `run-report.css` contains the page's scoped styles. `reportLabels.ts` maps protocol values to display text and holds metric definitions.

A standalone result reads the terminal task and saved review. A complete monitoring
snapshot supplies the summary directly. Runs in progress and older summaries
without that snapshot use the event stream. Execution records always replay the
timeline. An assessment still in the queue is polled independently of task status.

The record's return link leads to the originating report even after following
several timeline events. Reading another page preserves the tab, layer and expanded
evidence for that visit. An unsaved review is kept in tab memory for its exact run
and review revision. Only the review form's submit action writes it to the server.

**This tool request** appears inside a tool-related layer record and alongside
the original proposal under **Overview → Agent activity**. It joins records
from one run by the host-assigned call ID. Each numbered link opens the original
event. A partial snapshot can establish permission or dispatch while leaving
execution unknown. A check that withholds returned content leaves a recorded
successful execution intact.

Under **Agent activity → View model call details**, each timestamp is accompanied
by a description of the request or reply. The request describes the agent's role,
and the reply shows how many tools the model proposed when the receipt includes
that count. The next action has its own event link. The frontend rendering tests
exercise these descriptions in all three interface languages.

Following a false-block calculation opens the matching protection decision.
Links to an Agent proposal or a runtime decision focus its original event
in the timeline, including when there is no corresponding layer panel.

Under **Measured run data**, an incomplete token count shows only confirmed
usage. Expand **View usage by model call** for the request IDs and missing
receipts. Case comparison uses the same labels and receipt component.

An execution record compares its last received sequence with the latest one
saved in the task detail. A short response resumes at the last complete event,
including when the task has ended but a later cleanup event is still missing.
After three consecutive attempts with no progress, the page keeps the evidence
already on screen and offers **Refresh**. An in-page refresh resumes the same
run. A full browser reload rebuilds the timeline from durable server records.


Planned retrieval runs expose **What did the agent search for?** in the result
and execution record. It shows saved queries and matched passages. Only a
verified tool read contributes to the separate list of passages actually read.
