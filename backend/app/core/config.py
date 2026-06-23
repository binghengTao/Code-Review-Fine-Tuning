"""集中管理后端配置。

所有可变运行参数都从环境变量或 .env 注入，代码里只保留安全默认值。
这样本地演示、Docker Compose 和云端部署可以共用同一套源码。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置模型。

    Pydantic Settings 会自动读取环境变量；字段名就是环境变量名的大写形式。
    路径类配置使用 property 统一 resolve，避免服务层重复处理相对路径。
    """
    app_name: str = "CodeReview-FT"
    app_env: str = "development"
    api_prefix: str = "/api"
    backend_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = "sqlite:///./workspace/db.sqlite3"
    auto_create_tables: bool = True

    redis_url: str = "redis://127.0.0.1:6379/0"
    workspace_dir: Path = Field(default=Path("./workspace"))
    chroma_dir: Path = Field(default=Path("./workspace/chroma"))

    primary_model: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_fallback_model: str = "qwen3:4b"
    lora_base_url: str = "http://127.0.0.1:8010"
    model_timeout_seconds: int = 120

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        """把逗号分隔的 CORS 配置转换为 FastAPI 需要的列表。"""
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    @property
    def workspace_path(self) -> Path:
        return self.workspace_dir.resolve()

    @property
    def chroma_path(self) -> Path:
        return self.chroma_dir.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
