"""自动修复接口。

当前修复能力以高置信规则为主：能修复时返回 unified diff，
不能修复时返回明确中文说明，避免前端把空 diff 误解成异常。
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas import DiffOut, FixFileIn, FixIssueIn
from app.services.fix_service import fix_service

router = APIRouter(prefix="/fix", tags=["fix"])


@router.post("/issue", response_model=DiffOut)
def fix_issue(payload: FixIssueIn):
    """根据审核 issue 生成补丁。"""
    return fix_service.fix_issue(payload)


@router.post("/file", response_model=DiffOut)
def fix_file(payload: FixFileIn):
    """根据用户修复指令尝试生成整文件补丁。"""
    return fix_service.fix_file(payload)


@router.post("/generate-diff", response_model=DiffOut)
def generate_diff(payload: FixFileIn):
    """兼容接口：与 fix_file 复用同一实现。"""
    return fix_service.fix_file(payload)
