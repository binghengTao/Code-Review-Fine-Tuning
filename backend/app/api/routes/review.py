"""代码审核接口。

单文件审核用于快速演示和评测；项目级审核会先保证 RAG 索引存在，再写入审核任务和问题。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas import ReviewFileIn, ReviewProjectIn, ReviewResultOut, ReviewTaskOut
from app.services.review_service import ReviewService

router = APIRouter(prefix="/review", tags=["review"])


@router.post("/file", response_model=ReviewResultOut)
async def review_file(payload: ReviewFileIn, db: Session = Depends(get_db)):
    """审核一段代码或单个文件内容。"""
    return await ReviewService(db).review_file(payload)


@router.post("/project", response_model=ReviewResultOut)
async def review_project(payload: ReviewProjectIn, db: Session = Depends(get_db)):
    """审核整个项目，并返回结构化中文问题列表。"""
    return await ReviewService(db).review_project(
        payload.project_id, payload.model_version, payload.use_rag
    )


@router.get("/tasks/{task_id}", response_model=ReviewTaskOut)
def get_task(task_id: str, db: Session = Depends(get_db)):
    """查询项目级审核任务状态。"""
    task = ReviewService(db).get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/tasks/{task_id}/issues")
def get_task_issues(task_id: str, db: Session = Depends(get_db)):
    """查询某次审核任务产生的问题列表。"""
    return ReviewService(db).get_issues(task_id)
