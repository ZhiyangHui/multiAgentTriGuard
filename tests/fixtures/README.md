# Test fixtures

`tests/fixtures/`

Synthetic messages, policy examples, provider and tool doubles, and expected results.

## Responsibilities and boundaries

Use fictional data. A mock tool cannot establish that a real container enforces a restriction.

## Related modules

- [`tests/unit/`](../unit/README.md)
- [`tests/integration/`](../integration/README.md)
- [`datasets/`](../../datasets/README.md)

## Status

room_answers.json pairs multilingual model answers with their expected judgments. Unicode escapes preserve the original inputs when the JSON is decoded. A null judgment requires manual review. [Module milestones](../../docs/requirements/modules.md) · [Verification log](../../docs/development/verification.md) · [Project overview](../../README.md).

request_rate_example.json supplies externally labeled synthetic run outcomes and
hand-calculated expected counts. The batch integration test separately obtains
four request dispositions from the gateway, then compares the HTTP report and
the offline replay against these expectations.
