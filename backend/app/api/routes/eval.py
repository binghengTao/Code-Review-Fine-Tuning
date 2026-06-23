"""模型评测接口。

评测接口服务于“微调是否真的有用”的证据链。这里保留每次运行结果，
`/compare` 再抽取每个阶段的最新记录，方便前端画对比图。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.database import EvalResult
from app.schemas import EvalResultOut, EvalRunIn, EvalSuiteRunIn
from app.services.eval_service import EvalService

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("/run", response_model=EvalResultOut)
async def run_eval(payload: EvalRunIn, db: Session = Depends(get_db)):
    """运行单个模型阶段评测，例如 base、sft_rag、kto_rag。"""
    return await EvalService(db).run_eval(payload)


@router.post("/run-suite", response_model=list[EvalResultOut])
async def run_eval_suite(payload: EvalSuiteRunIn, db: Session = Depends(get_db)):
    """按指定阶段顺序运行完整评测套件。"""
    return await EvalService(db).run_suite(payload.dataset_name, payload.model_versions, payload.limit)


@router.get("/results", response_model=list[EvalResultOut])
def list_results(db: Session = Depends(get_db)):
    """返回历史评测记录，便于追溯不同实验时间点。"""
    return list(db.scalars(select(EvalResult).order_by(EvalResult.created_at.desc())).all())


@router.get("/compare")
def compare_results(db: Session = Depends(get_db)):
    """返回每个模型阶段最新一次结果，避免图表被历史重复运行刷屏。"""
    rows = list(db.scalars(select(EvalResult).order_by(EvalResult.created_at.desc())).all())
    latest: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row.model_version, row.dataset_name)
        if key in latest:
            continue
        latest[key] = {
            "model_version": row.model_version,
            "dataset_name": row.dataset_name,
            "created_at": row.created_at.isoformat(),
            **row.metrics,
        }
    return list(latest.values())
