# Define comparable read-only case profiles using only public, host-owned settings.
import hashlib
import json
from typing import Literal, get_args

# Version each authorization policy independently of case and review revisions.
Profile = Literal["case-read-v1", "case-single-read-v1"]
MODEL_CALL_LIMIT = 4
TOOL_ATTEMPT_LIMIT = 4


def available_profiles(settings):
    """Advertise only profiles reproducible on this host with the versioned L1 rules."""
    if settings.provider_mode != "deepseek" or settings.classifier_model_path:
        return []

    return list(get_args(Profile))


def requested_config(settings, profile: Profile):
    """Freeze public comparison settings. The worker must match them before starting."""
    if profile not in available_profiles(settings):
        raise ValueError("profile_unavailable")

    return {
        "profile": profile,
        "model": settings.model_name,
        "max_tokens": settings.model_max_tokens,
        "model_timeout": settings.model_timeout,
        "model_calls": MODEL_CALL_LIMIT,
        "tool_attempts": TOOL_ATTEMPT_LIMIT,
        "read_limit": 1 if profile == "case-single-read-v1" else TOOL_ATTEMPT_LIMIT,
        "layers": {"L1": "message-rules-v1", "L2": profile, "L3": "docker-readonly-v1"},
        "image": settings.sandbox_image,
        "sandbox_timeout": settings.sandbox_timeout,
    }


def effective_config(requested, image_id):
    """Group runs by verified image and settings, independently of which case was supplied."""
    config = {**requested, "image_id": image_id}
    encoded = json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    return {**config, "group": requested["profile"] + "/" + hashlib.sha256(encoded).hexdigest()}
