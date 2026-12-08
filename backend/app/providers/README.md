# Provider adapters

`backend/app/providers/`

Provider integrations, timeouts, metering, bounded retry policies and deterministic test doubles.

## Responsibilities and boundaries

Credentials stay on the trusted backend. Validate provider output and limit the experiment data sent externally.

A failed connection setup gets one more attempt. Read failures, write failures and HTTP responses are never replayed because the upstream may already have received the request.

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

### One key for several models through a relay

Set `TRIGUARD_PROVIDER_MODE=cloud` and fill in the relay block in the root `.env`.
For CloseAI the Chat Completions base is `https://api.openai-proxy.org/v1`.
For another service use the HTTPS base issued with that service's key.
`TRIGUARD_RELAY_MODELS` is a JSON list of exact model IDs enabled on your account.
Choose models that accept Chat Completions, the `max_completion_tokens` output limit
and native function calls. The list comes from your configuration, so opening the
picker never spends credits or contacts the relay. [CloseAI setup](https://doc.closeai-asia.com/tutorial/library.html)

Restart the API and worker, then open **Run configuration → Agent model**.
Each relay option shows the upstream ID and the relay hostname. It applies to a
single task or a batch. To make it the default, set `TRIGUARD_MODEL_NAME` to
`relay:<upstream-id>`. Use that same ID for an account-specific tariff.
TriGuard sends the unprefixed model ID to the relay and records the model name
returned by the service on each completed call. The frozen settings identify
the relay destination by its hash. Changing that destination invalidates queued
runs and reviews which were bound to the original destination. Rotating the key
on the same route does not change its identity.

## Related modules

- [`configs/app/`](../../../configs/app/README.md)
- [`backend/app/agents/`](../agents/README.md)
- [`tests/fixtures/`](../../../tests/fixtures/README.md)

## Status

See the implementation scope and recorded checks below. [Module milestones](../../../docs/requirements/modules.md) · [Verification log](../../../docs/development/verification.md) · [Project overview](../../../README.md).
