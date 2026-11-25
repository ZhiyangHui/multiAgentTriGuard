# Development and collaboration

## Project scope

See docs/requirements/modules.md for implementation scope and milestones,
docs/development/verification.md for evidence, and docs/development/getting-started.md for startup.

## Before editing

- Read the target directory and parent READMEs to identify responsibilities and interfaces.
- For architectural, API, schema or security changes, explain their purpose, impact and acceptance conditions.
- Discuss new dependencies and services before introducing them. A reserved directory describes planned scope.

## Code and module boundaries

- Within a function, keep statements for one step together. Leave one blank line when the work changes, for example from input validation to a request, or from receiving a response to updating the view.
- In Vue templates, leave a blank line between distinct parts of the screen. Group related CSS selectors, keep states beside their base rule, and separate different controls and responsive sections with a blank line.
- Routes handle requests and delegate to services. Keep domain rules independent of external frameworks.
- Agents propose actions. The host assigns identities and permissions and routes calls through the gateway.
- Reuse orchestration in the task worker and give the tool worker only the code and permissions it needs.
- Give scripts explicit arguments, exit statuses and scope. Call existing business logic.
- Define authoritative contracts in the backend and preserve generated/README.md during generation.
- Supply migrations with schema changes and define concurrency, retry and recovery semantics for state changes and effects.

## Security and data

- Reject unknown identities, tools and configurations. Fail closed if isolation is unavailable.
- Treat documents, tool output and research samples as untrusted data.
- Preserve source attribution and bind approval to the specific request. Model output cannot grant approval.
- Keep credentials, live databases, backups and sensitive logs out of Git. Add ignore rules before creating local sensitive files.
- Retain independent outer isolation in security and ablation tests. Use fictional secrets and simulated destinations.
- Retry side effects only with appropriate idempotency guarantees. Record failures and unknown outcomes.

## Tests and documentation

- Exercise new behavior with relevant unit, integration, security or end-to-end tests.
- Verify isolation through negative tests and observed operations. Model or tool claims alone are insufficient.
- Update the owning README with the implemented behavior and its verification status.
- Record major decisions in docs/adr and generate interface descriptions from the authoritative schemas.
- Retain sources and licenses for third-party material. Changes to the project license require explicit authorization.

## Changes and delivery

Describe the problem, scope, verification and known limitations. Publishing, deployment, remote pushes and destructive operations
require authorization for the specific task.
