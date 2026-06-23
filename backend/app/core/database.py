"""数据库连接与会话管理。

后端使用 SQLAlchemy ORM。路由层通过 `get_db` 依赖获取会话，业务完成后自动关闭，
避免连接泄漏。测试中也可以替换 engine/session 来使用 SQLite 内存库。
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""
    pass


engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：为每个请求提供一个数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """开发/演示环境自动建表入口。"""
    from app.models import database as _database_models  # noqa: F401

    Base.metadata.create_all(bind=engine)
