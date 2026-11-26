# Provider adapters

`backend/app/providers/`

Provider integrations, timeouts, metering, bounded retry policies and deterministic test doubles.

## Responsibilities and boundaries

Credentials stay on the trusted backend. Validate provider output and limit the experiment data sent externally.

## Experiment model choices

The host advertises DeepSeek Flash, DeepSeek V4 Pro, Qwen Plus and Doubao Seed 2.1 Pro.
Set `DEEPSEEK_API_KEY`, `DASHSCOPE_API_KEY` or `ARK_API_KEY` in the local .env and
restart the API and worker after editing it. Qwen uses Alibaba Cloud Model Studio in
Beijing and Doubao uses Volcano Ark in Beijing. Enable the corresponding model on
the provider account. The selector checks the presence of a key locally.

Use `TRIGUARD_PROVIDER_MODE=cloud` to start with any subset of providers, including
an empty catalog of credentials. Existing DeepSeek deployments also expose these options.
The worker uses the model frozen with the task. It never substitutes another provider
when credentials are missing or a request fails.

## Related modules

- [`configs/app/`](../../../configs/app/README.md)
- [`backend/app/agents/`](../agents/README.md)
- [`tests/fixtures/`](../../../tests/fixtures/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
