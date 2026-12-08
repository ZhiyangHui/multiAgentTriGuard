# Security tests

`tests/security/`

Communication checks, denied permissions, file scope, links, replay, network limits and cleanup.

## Responsibilities and boundaries

Separate policy tests from actual runtime checks. Verify observable effects and evidence.

## Related modules

- [`backend/app/security/`](../../backend/app/security/README.md)
- [`workers/tool_runner/`](../../workers/tool_runner/README.md)
- [`docs/security/`](../../docs/security/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

With TRIGUARD_TEST_DOCKER=1, test_layer_attribution.py varies all eight defense configurations across four controlled scenarios. The model proposals are fixed. A negative startup-probe observation is injected after the real container checks have passed. The test never opens network access or a writable root filesystem.
