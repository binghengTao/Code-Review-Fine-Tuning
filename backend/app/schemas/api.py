"""API 请求与响应模型。

Pydantic schema 是前后端契约：路由只接受这些结构，前端 TypeScript 类型也应与这里同步。
评测和模型注册相关字段保持扩展性，用于承载 PT/SFT/DPO/ORPO/KTO 多阶段实验。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProjectOut(BaseModel):
    id: str
    name: str
    language: str | None = None
    status: str
    file_count: int
    line_count: int
    language_stats: dict[str, int] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class FileOut(BaseModel):
    id: str
    file_path: str
    language: str
    line_count: int

    model_config = {"from_attributes": True}


class TreeNode(BaseModel):
    name: str
    path: str
    type: Literal["directory", "file"]
    language: str | None = None
    line_count: int = 0
    children: list["TreeNode"] = Field(default_factory=list)


class ProjectDetail(ProjectOut):
    files: list[FileOut] = Field(default_factory=list)


class RagBuildOut(BaseModel):
    """RAG 构建结果。

    warnings 用于把 Chroma 降级到 JSONL fallback 等可观测信息返回给前端。
    """
    project_id: str
    chunk_count: int
    vector_store: str
    message: str
    warnings: list[str] = Field(default_factory=list)


class RagQueryIn(BaseModel):
    project_id: str
    question: str
    top_k: int = Field(default=5, ge=1, le=12)
    model_version: str | None = None


class RagContext(BaseModel):
    file_path: str
    start_line: int
    end_line: int
    score: float
    content: str


class RagQueryOut(BaseModel):
    answer: str
    contexts: list[RagContext]
    model: str


class ReviewIssueOut(BaseModel):
    """审核输出的标准 issue 结构。

    前端、评测和修复模块都依赖这个结构，所以字段命名保持稳定。
    """
    id: str | None = None
    file: str
    line: int
    risk: Literal["high", "medium", "low"]
    type: str
    title: str
    description: str
    suggestion: str
    diff_patch: str | None = None


class ReviewFileIn(BaseModel):
    file_path: str = "snippet.py"
    language: str = "python"
    content: str
    model_version: str | None = None


class ReviewProjectIn(BaseModel):
    project_id: str
    model_version: str | None = None
    use_rag: bool = True


class ReviewTaskOut(BaseModel):
    id: str
    project_id: str | None = None
    model_version: str
    status: str
    summary: str | None = None
    created_at: datetime
    finished_at: datetime | None = None

    model_config = {"from_attributes": True}


class ReviewResultOut(BaseModel):
    summary: str
    issues: list[ReviewIssueOut]
    task_id: str | None = None
    model: str
    execution_backend: str = "unknown"
    adapter_service_ready: bool | None = None
    adapter_status_message: str | None = None


class FixIssueIn(BaseModel):
    issue: ReviewIssueOut
    original_code: str


class FixFileIn(BaseModel):
    file_path: str
    content: str
    instruction: str


class DiffOut(BaseModel):
    file_path: str
    diff_patch: str
    fixed_code: str
    message: str | None = None


class EvalRunIn(BaseModel):
    model_version: str = "base"
    dataset_name: str = "code_review_eval"
    limit: int | None = Field(default=None, ge=1)


class EvalSuiteRunIn(BaseModel):
    """完整微调链路评测请求。

    默认阶段覆盖从原始模型、RAG 到多种微调 Adapter 的对比，用来突出微调效果。
    """
    model_versions: list[str] = Field(
        default_factory=lambda: ["base", "rag", "pt", "sft", "sft_rag", "dpo_rag", "orpo_rag", "kto_rag"]
    )
    dataset_name: str = "code_review_eval"
    limit: int | None = Field(default=None, ge=1)


class EvalResultOut(BaseModel):
    id: str
    model_version: str
    dataset_name: str
    metrics: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class ModelVersionCreate(BaseModel):
    name: str
    base_model: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    adapter_path: str | None = None
    train_method: Literal["base", "pt", "sft", "dpo", "orpo", "kto", "rag", "rule"] = "sft"
    dataset_size: int = Field(default=0, ge=0)
    metrics: dict[str, Any] | None = None


class ModelVersionOut(BaseModel):
    id: str
    name: str
    base_model: str
    adapter_path: str | None = None
    train_method: str
    dataset_size: int
    metrics: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
