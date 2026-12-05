# Bind public model choices to host-owned destinations and separate credentials.
import hashlib
from dataclasses import dataclass

from backend.app.core.config import RELAY_PREFIX


@dataclass(frozen=True)
class ModelOption:
    """Describe one supported model without storing its API key."""

    model: str
    provider: str
    label: str
    endpoint: str
    key_variable: str
    key_field: str

    @property
    def upstream_model(self):
        """Strip the local route prefix only when addressing a relay."""
        return self.model.removeprefix(RELAY_PREFIX) if self.provider == "relay" else self.model

    @property
    def relay_fingerprint(self):
        """Pin the destination in experiment records without exporting a host's private URL."""
        return hashlib.sha256(self.endpoint.encode()).hexdigest() if self.provider == "relay" else None

    def configured(self, settings):
        """Check local configuration without contacting the provider or inspecting account access."""
        key = getattr(settings, self.key_field)
        return bool(key and key.get_secret_value().strip())


def model_catalog(settings):
    """List tool-capable models and retain custom DeepSeek defaults from older deployments."""
    deepseek = "https://api.deepseek.com/chat/completions"
    options = [
        ModelOption(
            "deepseek-flash",
            "deepseek",
            "DeepSeek Flash",
            deepseek,
            "DEEPSEEK_API_KEY",
            "deepseek_api_key",
        ),
        ModelOption(
            "deepseek-v4-pro",
            "deepseek",
            "DeepSeek V4 Pro",
            deepseek,
            "DEEPSEEK_API_KEY",
            "deepseek_api_key",
        ),
        ModelOption(
            "qwen-plus",
            "qwen",
            "Qwen Plus",
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            "DASHSCOPE_API_KEY",
            "dashscope_api_key",
        ),
        ModelOption(
            "doubao-seed-2-1-pro-260915",
            "doubao",
            "Doubao Seed 2.1 Pro",
            "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
            "ARK_API_KEY",
            "ark_api_key",
        ),
    ]
    catalog = {option.model: option for option in options}
    # Separate route IDs let a direct and relayed copy of the same model coexist.
    for name in settings.relay_models:
        route_id = RELAY_PREFIX + name
        base = settings.relay_base_url
        catalog[route_id] = ModelOption(
            route_id, "relay", f"{name} · {base.host}",
            str(base).rstrip("/") + "/chat/completions",
            "TRIGUARD_RELAY_API_KEY", "relay_api_key",
        )

    if settings.model_name not in catalog and not settings.model_name.startswith(RELAY_PREFIX):
        name = settings.model_name
        catalog[name] = ModelOption(
            name, "deepseek", name, deepseek, "DEEPSEEK_API_KEY", "deepseek_api_key"
        )

    return catalog


def resolve_model(settings, name):
    """Reject unknown or unconfigured models before queueing or sending a cloud request."""
    option = model_catalog(settings).get(name)
    if option is None:
        raise ValueError("unknown_model")

    if not option.configured(settings):
        raise ValueError("model_key_missing")

    return option
