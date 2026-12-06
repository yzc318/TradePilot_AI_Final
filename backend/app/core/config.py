from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", validate_assignment=True)

    app_env: Literal["local", "production", "cloud_demo"] = "local"
    database_url: str = f"sqlite:///{(ROOT / 'data' / 'tradepilot.db').as_posix()}"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    seed_demo_data: bool = True
    api_key: SecretStr | None = None
    cloud_demo_password: SecretStr | None = None
    cloud_demo_public: bool = False
    public_demo_search_24h_limit: int = Field(default=60, ge=0, le=200)
    public_demo_max_sessions: int = Field(default=64, ge=1, le=128)
    public_demo_session_seconds: int = Field(default=7200, ge=60, le=14400)
    host: Literal["127.0.0.1", "localhost", "0.0.0.0"] = "127.0.0.1"
    port: int = Field(default=8000, ge=1024, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR", "DEBUG"] = "INFO"

    ai_enabled: bool = False
    ai_provider: Literal["deepseek", "zhida"] = "deepseek"
    # Conservative cap on attempts in a rolling 24h period, per local data directory.
    zhida_local_24h_limit: int = Field(default=100, ge=0, le=100)
    deepseek_api_key: SecretStr | None = None
    ai_model: Literal["deepseek-flash", "deepseek-v4-pro", "zhida-fast-1p5", "zhida-thinking-1p5", "zhida-agent"] = "deepseek-flash"
    ai_timeout_seconds: float = Field(default=8.0, ge=1, le=12)
    serve_frontend: bool = True
    zhihu_demo_fallback: bool = True

    zhihu_access_secret: SecretStr | None = None
    zhihu_base_url: str = "https://developer.zhihu.com"
    zhihu_timeout_seconds: float = Field(default=6.0, ge=1, le=15)
    zhihu_cache_ttl_seconds: int = Field(default=604800, ge=60)
    zhihu_search_count: int = Field(default=5, ge=1, le=10)

    @field_validator("zhihu_base_url")
    @classmethod
    def validate_zhihu_base_url(cls, value: str) -> str:
        from urllib.parse import urlsplit
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment:
            raise ValueError("知乎接口地址必须是明确的 https 来源")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        url = make_url(value)
        if url.drivername != "sqlite" or not url.database or ":memory:" in url.database or url.query:
            raise ValueError("只支持无查询参数的 SQLite 文件数据库")
        database = Path(url.database)
        if not database.is_absolute():
            database = (ROOT / database).resolve()
        return str(url.set(database=database.as_posix()))

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: list[str]) -> list[str]:
        from urllib.parse import urlsplit
        for value in values:
            parts = urlsplit(value)
            if parts.scheme not in {"http", "https"} or not parts.netloc or parts.path or parts.query or parts.fragment or parts.username:
                raise ValueError("CORS 必须是明确的 http/https 来源，不得使用通配符")
        return values

    @model_validator(mode="after")
    def validate_production(self):
        if self.cloud_demo_public and self.app_env != "cloud_demo":
            raise ValueError("公开评审模式仅适用于 cloud_demo")
        if self.app_env == "cloud_demo":
            if self.api_key:
                raise ValueError("云端演示不使用 API_KEY")
            if self.cloud_demo_public:
                if not self.seed_demo_data or not self.zhihu_demo_fallback:
                    raise ValueError("公开评审必须启用演示数据和本地降级")
                if self.ai_enabled and self.ai_provider != "zhida":
                    raise ValueError("公开评审仅允许有额度保护的知乎直答")
            elif self.cloud_demo_password is None or len(self.cloud_demo_password.get_secret_value()) < 24:
                raise ValueError("云端演示必须配置至少24字符的 CLOUD_DEMO_PASSWORD")
        if self.app_env == "production":
            if self.seed_demo_data:
                raise ValueError("正式环境必须关闭测试客户初始化")
            if self.api_key is None or len(self.api_key.get_secret_value()) < 24:
                raise ValueError("正式环境必须配置至少24字符的 API_KEY")
        return self
