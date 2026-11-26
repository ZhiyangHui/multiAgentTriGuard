# Bind public model choices to host-owned destinations and separate credentials.
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelOption:
    """Describe one supported model without storing its API key."""

    model: str
    provider: str
    label: str
    endpoint: str
    key_variable: str
    key_field: str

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
    if settings.model_name not in catalog:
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
