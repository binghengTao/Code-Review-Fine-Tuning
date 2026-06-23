"""模型版本注册接口。

训练后的 Adapter 不进入仓库和数据库，只把名称、路径、训练方式和指标摘要登记进来，
供评测服务识别 `pt/sft/dpo/orpo/kto` 阶段。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.database import ModelVersion
from app.schemas import ModelVersionCreate, ModelVersionOut

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ModelVersionOut])
def list_models(db: Session = Depends(get_db)):
    return list(db.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc())).all())


@router.post("/register", response_model=ModelVersionOut)
def register_model(payload: ModelVersionCreate, db: Session = Depends(get_db)):
    """登记一个训练完成的模型版本或 Adapter 元数据。"""
    existing = db.scalars(
        select(ModelVersion).where(ModelVersion.name == payload.name)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"模型版本 '{payload.name}' 已存在")
    model = ModelVersion(
        name=payload.name,
        base_model=payload.base_model,
        adapter_path=payload.adapter_path,
        train_method=payload.train_method,
        dataset_size=payload.dataset_size,
        metrics=payload.metrics,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


@router.get("/{model_id}", response_model=ModelVersionOut)
def get_model(model_id: str, db: Session = Depends(get_db)):
    model = db.get(ModelVersion, model_id)
    if not model:
        raise HTTPException(status_code=404, detail="模型版本不存在")
    return model
