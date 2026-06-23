"""项目上传与项目元信息接口。

路由层只负责 HTTP 入参/错误码转换；zip 安全解压、文件扫描和数据库写入都放在
ProjectService 中，便于测试和复用。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas import ProjectDetail, ProjectOut, TreeNode
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("/upload", response_model=ProjectOut)
async def upload_project(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """上传 zip 源码项目。

    ValueError 通常来自文件类型、zip slip 或项目不存在等业务错误，统一转成 400。
    """
    try:
        return await ProjectService(db).upload_project(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return ProjectService(db).list_projects()


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = ProjectService(db).get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("/{project_id}/tree", response_model=list[TreeNode])
def get_tree(project_id: str, db: Session = Depends(get_db)):
    """返回前端目录树所需结构，而不是暴露数据库内部模型。"""
    try:
        return ProjectService(db).get_tree(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    try:
        ProjectService(db).delete_project(project_id)
        return {"ok": True}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
