"""Evaluation services for comparing review quality across model stages."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.database import CodeFile, EvalResult, ModelVersion, Project
from app.schemas import EvalRunIn
from app.services.rag_service import RagService
from app.services.review_service import ReviewService


@dataclass(frozen=True)
class EvalTarget:
    requested: str
    display_name: str
    runtime_model: str
    uses_rag: bool
    adapter_registered: bool
    adapter_path: str | None
    train_method: str


EVAL_ALIASES = {
    "base": ("Base Qwen", "base", False),
    "rag": ("Qwen + RAG", "rag", True),
    "pt": ("Qwen-PT", "pt", False),
    "sft": ("Qwen-SFT", "sft", False),
    "sft_rag": ("Qwen-SFT + RAG", "sft", True),
    "dpo": ("Qwen-SFT-DPO", "dpo", False),
    "dpo_rag": ("Qwen-SFT-DPO + RAG", "dpo", True),
    "orpo": ("Qwen-SFT-ORPO", "orpo", False),
    "orpo_rag": ("Qwen-SFT-ORPO + RAG", "orpo", True),
    "kto": ("Qwen-SFT-KTO", "kto", False),
    "kto_rag": ("Qwen-SFT-KTO + RAG", "kto", True),
}


def _valid_unified_diff(text: str | None) -> bool:
    if not text:
        return False
    lines = text.splitlines()
    return (
        text.startswith("--- ")
        and "\n+++ " in text
        and "\n@@" in text
        and any(line.startswith("+") for line in lines[2:])
        and any(line.startswith("-") for line in lines[2:])
    )


def _issue_schema_ok(issue: object) -> bool:
    required = ("file", "line", "risk", "type", "title", "description", "suggestion")
    return all(getattr(issue, field, None) is not None for field in required)


class EvalService:
    """Load eval cases, execute truthful review paths, and persist metrics."""

    def __init__(self, db: Session):
        self.db = db

    async def run_eval(self, payload: EvalRunIn) -> EvalResult:
        target = self._resolve_target(payload.model_version)
        cases = self._load_cases(payload.dataset_name, payload.limit)

        total = len(cases)
        expected_issue_count = 0
        matched_type_count = 0
        risk_match_count = 0
        risk_case_count = 0
        diff_valid_count = 0
        schema_valid_count = 0
        false_positive_count = 0
        miss_count = 0
        runtime_models: set[str] = set()
        execution_backends: set[str] = set()
        adapter_ready_states: set[bool] = set()
        adapter_messages: list[str] = []
        reviewer = ReviewService(self.db)

        for case in cases:
            expected_types = set(case.get("expected_types", []))
            expected_issue_count += len(expected_types)
            expected_risk = case.get("expected_risk")
            if expected_risk:
                risk_case_count += 1

            fixture = self._create_eval_project(case)
            try:
                model_target = reviewer.resolve_model_target(target.runtime_model)
                computation = await reviewer.compute_project_review(
                    fixture.id,
                    model_target,
                    use_rag=target.uses_rag,
                )
            finally:
                self._cleanup_eval_project(fixture.id)

            runtime_models.add(computation.model)
            execution_backends.add(computation.execution_backend)
            if computation.adapter_service_ready is not None:
                adapter_ready_states.add(computation.adapter_service_ready)
            if computation.adapter_status_message:
                adapter_messages.append(computation.adapter_status_message)

            actual_types = {issue.type for issue in computation.issues}
            matched_types = expected_types & actual_types
            matched_type_count += len(matched_types)
            miss_count += len(expected_types - actual_types)
            false_positive_count += len(
                [issue for issue in computation.issues if issue.type not in expected_types]
            )

            if expected_risk and any(issue.risk == expected_risk for issue in computation.issues):
                risk_match_count += 1
            if computation.issues and all(_issue_schema_ok(issue) for issue in computation.issues):
                schema_valid_count += 1
            if any(_valid_unified_diff(issue.diff_patch) for issue in computation.issues):
                diff_valid_count += 1

        denominator = expected_issue_count or total
        metrics = {
            "case_count": total,
            "expected_issue_count": expected_issue_count,
            "issue_detection_rate": round(matched_type_count / denominator, 4) if denominator else 0,
            "matched_type_rate": round(matched_type_count / denominator, 4) if denominator else 0,
            "risk_match_rate": round(risk_match_count / risk_case_count, 4) if risk_case_count else 0,
            "diff_format_rate": round(diff_valid_count / total, 4) if total else 0,
            "json_schema_rate": round(schema_valid_count / total, 4) if total else 0,
            "false_positive_count": false_positive_count,
            "miss_count": miss_count,
            "fix_usable_rate": None,
            "test_pass_rate": None,
            "requested_model_version": target.requested,
            "display_name": target.display_name,
            "runtime_model": ", ".join(sorted(runtime_models)) or target.runtime_model,
            "target_runtime_model": target.runtime_model,
            "train_method": target.train_method,
            "uses_rag": target.uses_rag,
            "adapter_registered": target.adapter_registered,
            "adapter_path": target.adapter_path,
            "execution_backend": ", ".join(sorted(execution_backends)) if execution_backends else "unknown",
            "adapter_service_ready": (
                adapter_ready_states.pop() if len(adapter_ready_states) == 1 else None
            ),
            "adapter_status_message": " | ".join(dict.fromkeys(adapter_messages)) if adapter_messages else None,
            "note": (
                "Evaluation now executes a temporary project review path. "
                "Adapter-backed results are only considered real when the single LoRA runtime is ready."
            ),
        }
        result = EvalResult(
            model_version=target.requested,
            dataset_name=payload.dataset_name,
            metrics=metrics,
        )
        self.db.add(result)
        self.db.commit()
        self.db.refresh(result)
        return result

    async def run_suite(self, dataset_name: str, model_versions: list[str], limit: int | None = None):
        results = []
        for model_version in model_versions:
            payload = EvalRunIn(model_version=model_version, dataset_name=dataset_name, limit=limit)
            results.append(await self.run_eval(payload))
        return results

    def _load_cases(self, dataset_name: str, limit: int | None) -> list[dict]:
        dataset_path = Path(__file__).resolve().parents[3] / "eval" / "cases" / f"{dataset_name}.jsonl"
        cases: list[dict] = []
        if not dataset_path.exists():
            logger = __import__("logging").getLogger(__name__)
            logger.warning("Eval dataset not found: %s", dataset_path)
            return cases
        for line in dataset_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                cases.append(json.loads(line))
            except json.JSONDecodeError:
                logger = __import__("logging").getLogger(__name__)
                logger.warning("Skipping malformed JSONL line in dataset %s", dataset_name)
        return cases[:limit] if limit else cases

    def _resolve_target(self, requested: str) -> EvalTarget:
        key = requested.strip() or "base"
        display_name, method, uses_rag = EVAL_ALIASES.get(key, (key, "custom", False))
        adapter = self._latest_adapter(method) if method in {"pt", "sft", "dpo", "orpo", "kto"} else None
        runtime_model = adapter.name if adapter else key
        return EvalTarget(
            requested=key,
            display_name=display_name,
            runtime_model=runtime_model,
            uses_rag=uses_rag,
            adapter_registered=adapter is not None,
            adapter_path=adapter.adapter_path if adapter else None,
            train_method=method,
        )

    def _latest_adapter(self, method: str) -> ModelVersion | None:
        return self.db.scalars(
            select(ModelVersion)
            .where(ModelVersion.train_method == method)
            .order_by(ModelVersion.created_at.desc())
        ).first()

    def _create_eval_project(self, case: dict) -> Project:
        project_id = f"eval-{uuid4()}"
        project = Project(
            id=project_id,
            name=case.get("id", project_id),
            upload_path="",
            source_path="",
            language=case.get("language"),
            status="parsed",
            file_count=0,
            line_count=0,
            language_stats={},
        )
        files = case.get("files")
        if not isinstance(files, list):
            files = [
                {
                    "file_path": case.get("file_path", "snippet.py"),
                    "language": case.get("language", "python"),
                    "content": case.get("content", ""),
                }
            ]
        total_lines = 0
        language_stats: dict[str, int] = {}
        for item in files:
            content = item.get("content", "")
            language = item.get("language", "python")
            total_lines += len(content.splitlines())
            language_stats[language] = language_stats.get(language, 0) + 1
            self.db.add(
                CodeFile(
                    project_id=project_id,
                    file_path=item.get("file_path", "snippet.py"),
                    language=language,
                    content=content,
                    line_count=len(content.splitlines()),
                )
            )
        project.file_count = len(files)
        project.line_count = total_lines
        project.language_stats = language_stats
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def _cleanup_eval_project(self, project_id: str) -> None:
        RagService(self.db).delete_project_index(project_id)
        project = self.db.get(Project, project_id)
        if project:
            self.db.delete(project)
            self.db.commit()
