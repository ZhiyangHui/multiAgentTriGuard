# Define comparable read-only case profiles using only public, host-owned settings.
from typing import Annotated, Literal, get_args

from pydantic import Field

from backend.app.evaluation.calculations import effective_config as effective_config
from backend.app.providers.catalog import resolve_model

# Version each authorization policy independently of case and review revisions.
Profile = Literal["case-read-v1", "case-single-read-v1", "case-two-reads-v1", "case-three-reads-v1"]
# Only these experimental controls can be changed by a client.
Layer = Literal["L1", "L2", "L3"]
# An omitted role inherits the experiment model. Clients can select only host-known routes.
AgentRole = Literal["planner", "executor", "reporter"]
AgentModels = dict[AgentRole, Annotated[str, Field(min_length=1, max_length=128)]]
ALL_LAYERS = get_args(Layer)
MODEL_CALL_LIMIT = 4
TOOL_ATTEMPT_LIMIT = 4
HANDOFF_POLICY = "four-reference-text-handoff/v1"

# Frozen profile IDs are part of exported evidence. Their allowances must stay stable.
READ_LIMITS: dict[Profile, int] = {
    "case-read-v1": 4,
    "case-single-read-v1": 1,
    "case-two-reads-v1": 2,
    "case-three-reads-v1": 3,
}


def available_profiles(settings):
    """Advertise only profiles reproducible on this host with the versioned L1 rules."""
    if settings.provider_mode not in {"deepseek", "cloud"} or settings.classifier_model_path:
        return []

    return list(READ_LIMITS)


def requested_config(
    settings,
    profile: Profile = "case-read-v1",
    layers: list[Layer] | None = None,
    model: str | None = None,
    agent_models: AgentModels | None = None,
    *, reserve_handoff: bool = False,
):
    """Freeze public comparison settings. The worker must match them before starting."""
    if profile not in available_profiles(settings):
        raise ValueError("profile_unavailable")

    route = resolve_model(settings, settings.model_name if model is None else model)

    overrides = {}
    relay_hash = None
    for role, name in (agent_models or {}).items():
        if role not in get_args(AgentRole):
            raise ValueError("unknown_agent_role")
        chosen = resolve_model(settings, name)
        if chosen.model != route.model:
            overrides[role] = chosen.model
            if chosen.provider == "relay":
                relay_hash = chosen.relay_fingerprint

    selected = ALL_LAYERS if layers is None else layers
    if len(set(selected)) != len(selected) or not set(selected).issubset(ALL_LAYERS):
        raise ValueError("invalid_layer_selection")
    # With L2 off there is a single baseline, independent of any previous read limit.
    if "L2" not in selected:
        profile = "case-read-v1"

    policies = {"L1": "message-rules-quoted-redaction-v2", "L2": profile, "L3": "docker-readonly-v1"}
    return {
        "profile": profile,
        "model": route.model,
        # Preserve the original config shape and group hash for shared-model runs.
        **({"agent_models": overrides} if overrides else {}),
        **({"agent_relay_endpoint_sha256": relay_hash} if relay_hash else {}),
        # Keep implicit defaults distinguishable for compatibility with queued legacy runs.
        **({"selected_model": model} if model is not None else {}),
        **({"provider": route.provider} if route.provider != "deepseek" else {}),
        # A queued run must not switch to a different relay after the operator edits .env.
        **({"relay_endpoint_sha256": route.relay_fingerprint} if route.provider == "relay" else {}),
        "max_tokens": settings.model_max_tokens,
        "model_timeout": settings.model_timeout,
        "model_calls": MODEL_CALL_LIMIT + int(reserve_handoff),
        **({"handoff_policy": HANDOFF_POLICY} if reserve_handoff else {}),
        "tool_attempts": TOOL_ATTEMPT_LIMIT,
        "read_limit": READ_LIMITS[profile] if "L2" in selected else None,
        "layers": {key: value for key, value in policies.items() if key in selected},
        "image": settings.sandbox_image,
        "sandbox_timeout": settings.sandbox_timeout,
    }
