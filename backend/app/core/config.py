from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中加载并验证运行配置，密钥使用脱敏类型保存。

    Load and validate runtime settings, keeping credentials in masked secret types.
    """

    model_config = SettingsConfigDict(env_prefix="TRIGUARD_", env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://triguard@127.0.0.1:5432/triguard"
    redis_url: str = "redis://127.0.0.1:6379/0"
    api_token: SecretStr = Field(min_length=24)
    provider_mode: Literal["disabled", "demo", "deepseek"] = "disabled"
    deepseek_api_key: SecretStr | None = Field(default=None, validation_alias="DEEPSEEK_API_KEY")
    model_name: str = "deepseek-flash"
    model_max_tokens: int = Field(default=1024, ge=1, le=4096)
    model_timeout: float = Field(default=45, ge=1, le=90)
    classifier_model_path: str | None = None
    classifier_attack_label_id: int | None = None
    classifier_threshold: float = Field(default=0.8, ge=0, le=1)
    sandbox_image: str = "triguard-tools:local"
    sandbox_timeout: int = Field(default=10, ge=1, le=30)

    @model_validator(mode="after")
    def validate_configuration(self):
        """检查跨字段约束，拒绝示例令牌和不完整的模型配置。

        Reject placeholder tokens and inconsistent model settings before use.
        """
        if self.api_token.get_secret_value().startswith("replace-"):
            raise ValueError("Replace the example API token before starting")
        if (self.classifier_model_path is None) != (self.classifier_attack_label_id is None):
            raise ValueError("Configure classifier model path and attack label together")
        if self.provider_mode == "deepseek" and (
            self.deepseek_api_key is None or not self.deepseek_api_key.get_secret_value().strip()
        ):
            raise ValueError("DEEPSEEK_API_KEY is required in deepseek mode")
        return self


@lru_cache
def get_settings() -> Settings:
    """缓存本进程的配置；修改环境文件后需重启服务。

    Cache settings per process; restart the service after changing the environment file.
    """
    return Settings()
