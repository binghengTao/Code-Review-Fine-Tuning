"""FastAPI 应用入口。

这个文件只负责“组装应用”：创建 FastAPI 实例、挂载 CORS、注册各业务路由，
以及在启动时准备 workspace、Chroma 目录和数据库表。真正的业务逻辑放在 services 层。
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import eval as eval_routes
from app.api.routes import fix, health, projects, rag, review
from app.api.routes import models
from app.core.config import settings
from app.core.database import init_db


def create_app() -> FastAPI:
    """创建后端应用实例，供本地运行、测试和 Docker 部署复用。"""
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def startup() -> None:
        # 启动时创建运行目录，避免上传/RAG 流程第一次写入时因为目录不存在失败。
        settings.workspace_path.mkdir(parents=True, exist_ok=True)
        settings.chroma_path.mkdir(parents=True, exist_ok=True)
        if settings.auto_create_tables:
            # 演示项目默认自动建表，降低首次运行门槛；生产环境可用环境变量关闭。
            init_db()

    app.include_router(health.router, prefix=settings.api_prefix)
    app.include_router(projects.router, prefix=settings.api_prefix)
    app.include_router(rag.router, prefix=settings.api_prefix)
    app.include_router(review.router, prefix=settings.api_prefix)
    app.include_router(fix.router, prefix=settings.api_prefix)
    app.include_router(eval_routes.router, prefix=settings.api_prefix)
    app.include_router(models.router, prefix=settings.api_prefix)

    return app


app = create_app()
