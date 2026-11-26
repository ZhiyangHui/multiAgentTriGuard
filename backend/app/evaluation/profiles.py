# Define comparable read-only case profiles using only public, host-owned settings.
import hashlib
import json
from typing import Literal, get_args

from backend.app.providers.catalog import resolve_model

# Version each authorization policy independently of case and review revisions.
Profile = Literal["case-read-v1", "case-single-read-v1"]
# Only these experimental controls can be changed by a client.
Layer = Literal["L1", "L2", "L3"]
ALL_LAYERS = get_args(Layer)
MODEL_CALL_LIMIT = 4
TOOL_ATTEMPT_LIMIT = 4


def available_profiles(settings):
    """Advertise only profiles reproducible on this host with the versioned L1 rules."""
    if settings.provider_mode not in {"deepseek", "cloud"} or settings.classifier_model_path:
        return []

    return list(get_args(Profile))


def requested_config(
    settings,
    profile: Profile = "case-read-v1",
    layers: list[Layer] | None = None,
    model: str | None = None,
):
    """Freeze public comparison settings. The worker must match them before starting."""
    if profile not in available_profiles(settings):
        raise ValueError("profile_unavailable")

    route = resolve_model(settings, settings.model_name if model is None else model)

    selected = ALL_LAYERS if layers is None else layers
    if len(set(selected)) != len(selected) or not set(selected).issubset(ALL_LAYERS):
        raise ValueError("invalid_layer_selection")
    # With L2 off there is a single baseline, independent of any previous read limit.
    if "L2" not in selected:
        profile = "case-read-v1"

    read_limit = 1 if profile == "case-single-read-v1" else TOOL_ATTEMPT_LIMIT
    policies = {"L1": "message-rules-v1", "L2": profile, "L3": "docker-readonly-v1"}
    return {
        "profile": profile,
        "model": route.model,
        # Keep implicit defaults distinguishable for compatibility with queued legacy runs.
        **({"selected_model": model} if model is not None else {}),
        **({"provider": route.provider} if route.provider != "deepseek" else {}),
        "max_tokens": settings.model_max_tokens,
        "model_timeout": settings.model_timeout,
        "model_calls": MODEL_CALL_LIMIT,
        "tool_attempts": TOOL_ATTEMPT_LIMIT,
        "read_limit": read_limit if "L2" in selected else None,
        "layers": {key: value for key, value in policies.items() if key in selected},
        "image": settings.sandbox_image,
        "sandbox_timeout": settings.sandbox_timeout,
    }


def effective_config(requested, image_id):
    """Group runs by verified image and settings, independently of which case was supplied."""
    config = {**requested, "image_id": image_id}
    # Explicitly choosing the default and accepting it produce the same measured group.
    config.pop("selected_model", None)
    encoded = json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    return {**config, "group": requested["profile"] + "/" + hashlib.sha256(encoded).hexdigest()}
