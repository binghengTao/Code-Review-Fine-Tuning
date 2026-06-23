"""健康检查接口。

除了应用自身状态，还会展示 Redis、Ollama、本地可用模型和 RAG 存储状态，
用于快速定位本地演示环境缺了哪个服务。
"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.core.redis_client import redis_health
from app.services.model_service import model_service
from app.services.rag_service import RagService

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health() -> dict:
    """聚合运行依赖状态，前端首页直接消费该结果。"""
    ollama = await model_service.ollama_status()
    chroma_available = RagService(None)._can_use_chroma()
    return {
        "app": settings.app_name,
        "env": settings.app_env,
        "redis": redis_health(),
        "ollama": ollama,
        "ollama_models": ollama["models"],
        "rag": {
            "chroma_available": chroma_available,
            "chroma_dir": str(settings.chroma_path),
            "fallback_dir": str(settings.workspace_path / "chroma_fallback"),
            "message": "Chroma 可用。" if chroma_available else "Chroma 不可用，将使用 JSONL fallback。",
        },
    }
