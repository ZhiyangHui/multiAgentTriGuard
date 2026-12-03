# Load typed settings for trusted services and validate coupled options at startup.
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Quoted decimal rates survive JSON and offline replay without binary rounding.
TokenRate = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$")]


class ModelTariff(BaseModel):
    """Account-specific rates in one currency per million tokens for a selected model."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    version: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,80}$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    input_per_million: TokenRate
    output_per_million: TokenRate
    # Omit only for a flat input price that also applies to cache hits.
    cached_input_per_million: TokenRate | None = None


class Settings(BaseSettings):
    """Load and validate runtime settings, keeping credentials in masked secret types."""

    model_config = SettingsConfigDict(env_prefix="TRIGUARD_", env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://triguard@127.0.0.1:5432/triguard"
    redis_url: str = "redis://127.0.0.1:6379/0"
    provider_mode: Literal["disabled", "demo", "deepseek", "cloud"] = "disabled"
    deepseek_api_key: SecretStr | None = Field(default=None, validation_alias="DEEPSEEK_API_KEY")
    # Each endpoint receives only its own credential. Unconfigured models remain visible.
    dashscope_api_key: SecretStr | None = Field(default=None, validation_alias="DASHSCOPE_API_KEY")
    ark_api_key: SecretStr | None = Field(default=None, validation_alias="ARK_API_KEY")
    model_name: str = "deepseek-flash"
    model_tariffs: dict[str, ModelTariff] = Field(default_factory=dict)
    model_max_tokens: int = Field(default=1024, ge=1, le=4096)
    model_timeout: float = Field(default=45, ge=1, le=90)
    classifier_model_path: str | None = None
    classifier_attack_label_id: int | None = None
    classifier_threshold: float = Field(default=0.8, ge=0, le=1)
    sandbox_image: str = "triguard-tools:local"
    sandbox_timeout: int = Field(default=10, ge=1, le=30)

    @model_validator(mode="after")
    def validate_configuration(self):
        """Reject inconsistent model settings before use."""
        if (self.classifier_model_path is None) != (self.classifier_attack_label_id is None):
            raise ValueError("Configure classifier model path and attack label together")
        if self.provider_mode == "deepseek" and (
            self.deepseek_api_key is None or not self.deepseek_api_key.get_secret_value().strip()
        ):
            raise ValueError("DEEPSEEK_API_KEY is required in deepseek mode")

        return self


@lru_cache
def get_settings() -> Settings:
    """Cache settings per process; restart the service after changing the environment file."""
    return Settings()
