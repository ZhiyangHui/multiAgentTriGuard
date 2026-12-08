# Execution isolation (L3)

`backend/app/security/sandbox/`

Isolation adapters, launch arguments, mounts, quotas, timeouts and cleanup.

## Responsibilities and boundaries

The host controls mounts and runtime arguments. A failed isolation backend must never execute the request on the host.

## Related modules

- [`workers/tool_runner/`](../../../../workers/tool_runner/README.md)
- [`deploy/sandbox/`](../../../../deploy/sandbox/README.md)
- [`tests/security/`](../../../../tests/security/README.md)

session.py verifies effective Docker settings on every run. Selecting L3 also tests network, write and path boundaries before dispatch. It reclaims the per-run container on exit, with a 600-second maximum idle lifetime. docker.py retains the earlier one-shot adapter.

For a new batch, the first successful local lookup reserves an immutable Docker
image ID before launching the container. All subsequent slots inspect that ID
directly and launch with pulling disabled. The daemon's container inspection
confirms the image actually used. An unavailable reserved ID stops the slot
before any model call. The API does not need access to the Docker daemon.

A standalone example rerun can explicitly require its original image. Admission
derives the ID from a startup event owned by this workspace under the current
tool reference. The worker verifies that exact ID locally before creating the
container. A missing image produces a startup diagnostic with zero model calls.

Startup failures identify the step that stopped the run: image lookup, container
launch, settings verification, input preparation, or the boundary self-test.
The worker records the step and its generated container name without storing
Docker output in the diagnostic. No Agent operation starts after a failed check.

If removal fails, the host checks the exact container name. An unconfirmed
removal gets its own event even after cancellation. The first failure remains
the reason the run stopped. The same reference appears in the worker log.

New boundary self-test events include host-measured elapsed milliseconds for the check. Container launch, source preparation and event persistence are outside this interval. Older events can still verify the boundaries without a timing measurement.

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../../docs/requirements/modules.md) · [Verification log](../../../../docs/development/verification.md) · [Project overview](../../../../README.md).

An optional frozen case field, l3_page_grants, maps every uploaded attachment ID to the pages available to this recipient. With L3 enabled, admission selects pages from the owner-verified upload before the worker stages any bytes. An empty grant stages an empty file at the original path. Split mixed-customer records onto separate source pages or MD paragraphs before granting access. Existing cases retain their original isolation policy. SHA-256 receipts for the staged file and actual tool read identify the view used in the run. Trusted host evaluation and archive storage retain the original case.
