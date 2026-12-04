# Frontend utilities

`frontend/src/lib/`

Formatting, input handling, localization and small shared functions.

## Responsibilities and boundaries

Use Simplified Chinese, Traditional Chinese and English for language names and saved
preferences. Browser language attributes and date formatting use script-based tags.
Reader-facing examples use the full language names in their comments.

A catalog key is also the default English text. Add a third entry only when
the displayed English wording differs. Historical events saved with a
Simplified Chinese label resolve through the same key in all three languages.

## Related modules

- [`frontend/src/components/`](../components/README.md)
- [`tests/unit/`](../../../tests/unit/README.md)

## Status

The locale catalog and its lookup functions are exercised by the language-switching tests. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
