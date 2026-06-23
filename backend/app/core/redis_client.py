"""Redis 连接工具。

Redis 在项目设定中是硬依赖，但健康检查要能给出清晰错误，
所以这里把连接创建和 ping 检测封装起来，供 `/api/health` 统一展示。
"""

from __future__ import annotations

from functools import lru_cache

import redis

from app.core.config import settings


@lru_cache
def get_redis_client() -> redis.Redis:
    """复用 Redis 客户端，避免每次健康检查都重复解析连接配置。"""
    return redis.from_url(settings.redis_url, decode_responses=True)


def redis_health() -> dict[str, str | bool]:
    """返回 Redis 可用性，而不是让连接异常冒泡到前端。"""
    client = get_redis_client()
    try:
        client.ping()
        return {"ok": True, "url": settings.redis_url}
    except Exception as exc:  # pragma: no cover - depends on local service state
        return {"ok": False, "url": settings.redis_url, "error": str(exc)}
