from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.database import CodeChunk, CodeFile, ModelVersion, Project, ReviewIssue, ReviewTask
from app.schemas import ReviewFileIn, ReviewIssueOut, ReviewResultOut
from app.services.model_service import ModelExecutionTarget, model_service
from app.services.rag_service import RagService, RetrievedContext
from app.utils.diff import unified_diff
from app.utils.json_parser import extract_json_object

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProjectReviewComputation:
    """Carry the full computed project review before optional persistence."""

    issues: list[ReviewIssueOut]
    summary: str
    model: str
    execution_backend: str = "unknown"
    adapter_service_ready: bool | None = None
    adapter_status_message: str | None = None
    contexts: list[RetrievedContext] | None = None


class ReviewService:
    """Organize snippet review, project review, and persisted review tasks."""

    def __init__(self, db: Session):
        self.db = db

    async def review_file(self, payload: ReviewFileIn) -> ReviewResultOut:
        rule_issues = self._rule_review(payload.file_path, payload.language, payload.content)
        prompt = self._build_file_review_prompt(payload.file_path, payload.language, payload.content)
        model_target = self.resolve_model_target(payload.model_version or "")
        model_result = await model_service.generate(prompt, model_target)
        model_issues = self._parse_model_issues(model_result.text)
        issues = self._merge_issues(rule_issues, model_issues)
        summary = self._summary(issues)
        return ReviewResultOut(
            summary=summary,
            issues=issues,
            task_id=None,
            model=model_result.model,
            execution_backend=model_result.execution_backend,
            adapter_service_ready=model_result.adapter_service_ready,
            adapter_status_message=model_result.adapter_status_message,
        )

    async def compute_project_review(
        self, project_id: str, model_version: str | ModelExecutionTarget | None = None, use_rag: bool = True
    ) -> ProjectReviewComputation:
        files = self._get_project_files_or_raise(project_id)

        rule_issues: list[ReviewIssueOut] = []
        for file in files:
            rule_issues.extend(self._rule_review(file.file_path, file.language, file.content))

        contexts: list[RetrievedContext] = []
        context_label = "retrieved project context"
        if use_rag:
            rag = RagService(self.db)
            chunk_count = self.db.scalar(
                select(func.count()).select_from(CodeChunk).where(CodeChunk.project_id == project_id)
            )
            if not chunk_count:
                rag.build_project_index(project_id)
            contexts = rag.query(project_id, "security risk bug maintainability diff patch", top_k=8)
        else:
            contexts = self._project_contexts_from_files(files)
            context_label = "direct project file context"

        prompt = self._build_project_review_prompt(contexts, rule_issues, context_label)
        model_result = await model_service.generate(prompt, model_version)
        model_issues = self._parse_model_issues(model_result.text)
        issues = self._merge_issues(rule_issues, model_issues)
        return ProjectReviewComputation(
            issues=issues,
            summary=self._summary(issues),
            model=model_result.model,
            execution_backend=model_result.execution_backend,
            adapter_service_ready=model_result.adapter_service_ready,
            adapter_status_message=model_result.adapter_status_message,
            contexts=contexts,
        )

    async def review_project(
        self, project_id: str, model_version: str | ModelExecutionTarget | None = None, use_rag: bool = True
    ) -> ReviewResultOut:
        self._get_project_files_or_raise(project_id)
        computation = await self.compute_project_review(project_id, model_version, use_rag)
        task = ReviewTask(
            project_id=project_id,
            model_version=computation.model,
            status="running",
        )
        self.db.add(task)
        self.db.flush()

        for issue in computation.issues:
            self.db.add(
                ReviewIssue(
                    task_id=task.id,
                    file_path=issue.file,
                    line_number=issue.line,
                    risk_level=issue.risk,
                    issue_type=issue.type,
                    title=issue.title,
                    description=issue.description,
                    suggestion=issue.suggestion,
                    diff_patch=issue.diff_patch,
                )
            )

        task.status = "completed"
        task.summary = computation.summary
        task.model_version = computation.model
        task.finished_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(task)
        return ReviewResultOut(
            summary=computation.summary,
            issues=computation.issues,
            task_id=task.id,
            model=computation.model,
            execution_backend=computation.execution_backend,
            adapter_service_ready=computation.adapter_service_ready,
            adapter_status_message=computation.adapter_status_message,
        )

    def get_task(self, task_id: str) -> ReviewTask | None:
        return self.db.get(ReviewTask, task_id)

    def get_issues(self, task_id: str) -> list[ReviewIssueOut]:
        rows = list(self.db.scalars(select(ReviewIssue).where(ReviewIssue.task_id == task_id)).all())
        return [
            ReviewIssueOut(
                id=row.id,
                file=row.file_path,
                line=row.line_number,
                risk=row.risk_level,
                type=row.issue_type,
                title=row.title,
                description=row.description,
                suggestion=row.suggestion,
                diff_patch=row.diff_patch,
            )
            for row in rows
        ]

    def resolve_model_target(self, requested: str) -> ModelExecutionTarget:
        requested_name = requested.strip()
        adapter = self._latest_adapter(requested_name)
        if adapter:
            return ModelExecutionTarget(
                requested_name=requested_name,
                runtime_model=adapter.name,
                base_model=adapter.base_model,
                adapter_path=adapter.adapter_path,
                use_lora=True,
            )
        return ModelExecutionTarget(
            requested_name=requested_name,
            runtime_model=requested_name,
            base_model=settings.primary_model,
        )

    def _latest_adapter(self, model_name: str) -> ModelVersion | None:
        return self.db.scalars(
            select(ModelVersion).where(ModelVersion.name == model_name).order_by(ModelVersion.created_at.desc())
        ).first()

    def _get_project_files_or_raise(self, project_id: str) -> list[CodeFile]:
        project = self.db.get(Project, project_id)
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        files = list(self.db.scalars(select(CodeFile).where(CodeFile.project_id == project_id)).all())
        if not files:
            raise ValueError(f"Project has no indexed files: {project_id}")
        return files

    def _project_contexts_from_files(
        self, files: list[CodeFile], max_files: int = 8, max_chars_per_file: int = 1600
    ) -> list[RetrievedContext]:
        contexts: list[RetrievedContext] = []
        for file in files[:max_files]:
            contexts.append(
                RetrievedContext(
                    file_path=file.file_path,
                    start_line=1,
                    end_line=min(file.line_count, 200),
                    score=1.0,
                    content=file.content[:max_chars_per_file],
                )
            )
        return contexts

    def _rule_review(self, file_path: str, language: str, content: str) -> list[ReviewIssueOut]:
        issues: list[ReviewIssueOut] = []
        lines = content.splitlines()
        for index, line in enumerate(lines, start=1):
            stripped = line.strip()
            lower = stripped.lower()
            if language in {"python", "javascript", "typescript", "vue"} and re.search(
                r"\b(eval|exec)\s*\(", stripped
            ):
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "high",
                        "security",
                        "Dangerous dynamic execution",
                        "User-controlled input reaches eval/exec style execution.",
                        "Remove dynamic execution or replace it with a strict allowlist parser.",
                    )
                )
            if re.search(r"(password|secret|api_key|token)\s*=\s*['\"][^'\"]+['\"]", lower):
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "high",
                        "security",
                        "Hard-coded secret detected",
                        "A likely credential or token is committed directly in source.",
                        "Move the secret to environment or secret storage and rotate the leaked value.",
                    )
                )
            if ("select " in lower or "delete " in lower or "update " in lower) and (
                "+" in stripped or "format(" in stripped or "f\"" in stripped or "f'" in stripped
            ):
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "high",
                        "security",
                        "Possible SQL injection",
                        "The SQL statement appears to be built through string interpolation or concatenation.",
                        "Use parameterized queries and validate user input before execution.",
                    )
                )
            if stripped == "except:" or stripped.startswith("except Exception"):
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "medium",
                        "reliability",
                        "Overly broad exception handling",
                        "The handler catches too much and can hide real failures.",
                        "Catch specific exception types and add enough logging for diagnosis.",
                    )
                )
            if "shell=True" in stripped:
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "high",
                        "security",
                        "Shell execution injection risk",
                        "The process is executed through a shell, which may interpret unsafe input.",
                        "Pass an argument list and avoid shell=True.",
                    )
                )
            if re.search(r"return\s+\w+\s*/\s*\w+", stripped):
                fixed = self._fix_division(content, index)
                issues.append(
                    self._issue(
                        file_path,
                        index,
                        "medium",
                        "bug",
                        "Division is missing a zero guard",
                        "The divisor is not checked before division, so zero can raise at runtime.",
                        "Validate the divisor before dividing and raise a clear business error.",
                        unified_diff(file_path, content, fixed) if fixed != content else None,
                    )
                )
        return issues

    def _issue(
        self,
        file_path: str,
        line: int,
        risk: str,
        issue_type: str,
        title: str,
        description: str,
        suggestion: str,
        diff_patch: str | None = None,
    ) -> ReviewIssueOut:
        return ReviewIssueOut(
            file=file_path,
            line=line,
            risk=cast("high | medium | low", risk),
            type=issue_type,
            title=title,
            description=description,
            suggestion=suggestion,
            diff_patch=diff_patch,
        )

    def _fix_division(self, content: str, line_number: int) -> str:
        lines = content.splitlines()
        target = lines[line_number - 1]
        match = re.search(r"return\s+(\w+)\s*/\s*(\w+)", target)
        if not match:
            return content
        divisor = match.group(2)
        indent = target[: len(target) - len(target.lstrip())]
        guard = [
            f"{indent}if {divisor} == 0:",
            f'{indent}    raise ValueError("divisor must not be zero")',
        ]
        return "\n".join(lines[: line_number - 1] + guard + lines[line_number - 1 :])

    def _parse_model_issues(self, text: str) -> list[ReviewIssueOut]:
        parsed = extract_json_object(text)
        if not parsed:
            return []
        raw_issues = parsed.get("issues", [])
        issues = []
        for raw in raw_issues if isinstance(raw_issues, list) else []:
            try:
                issues.append(
                    ReviewIssueOut(
                        file=raw.get("file", "unknown"),
                        line=int(raw.get("line", 1)),
                        risk=raw.get("risk", "low"),
                        type=raw.get("type", "model"),
                        title=raw.get("title", "Model finding"),
                        description=raw.get("description", ""),
                        suggestion=raw.get("suggestion", ""),
                        diff_patch=raw.get("diff_patch"),
                    )
                )
            except Exception:
                logger.warning("Dropped model issue with non-standard fields: %s", raw)
                continue
        return issues

    def _merge_issues(
        self, rule_issues: list[ReviewIssueOut], model_issues: list[ReviewIssueOut]
    ) -> list[ReviewIssueOut]:
        seen: set[tuple[str, int, str]] = set()
        merged: list[ReviewIssueOut] = []
        for issue in rule_issues + model_issues:
            key = (issue.file, issue.line, issue.title.lower())
            if key in seen:
                continue
            seen.add(key)
            merged.append(issue)
        return merged

    def _summary(self, issues: list[ReviewIssueOut]) -> str:
        if not issues:
            return "No high-confidence code issues were found."
        counts = {"high": 0, "medium": 0, "low": 0}
        for issue in issues:
            counts[issue.risk] += 1
        return (
            f"Found {len(issues)} issues: "
            f"{counts['high']} high, {counts['medium']} medium, {counts['low']} low."
        )

    def _build_file_review_prompt(self, file_path: str, language: str, content: str) -> str:
        return f"""
You are a senior code reviewer. Review the following {language} file and return JSON only.
Schema:
{{"summary":"brief summary","issues":[{{"file":"{file_path}","line":1,"risk":"high|medium|low","type":"security|bug|style|reliability","title":"short title","description":"why this matters","suggestion":"actionable fix","diff_patch":"optional unified diff"}}]}}

File: {file_path}
```{language}
{content[:12000]}
```
""".strip()

    def _build_project_review_prompt(
        self, contexts: list[RetrievedContext], rule_issues: list[ReviewIssueOut], context_label: str
    ) -> str:
        context_text = "\n\n".join(
            f"{item.file_path}:{item.start_line}-{item.end_line}\n{item.content[:1600]}"
            for item in contexts
        )
        rule_text = "\n".join(
            f"- {issue.file}:{issue.line} [{issue.risk}/{issue.type}] {issue.title}: {issue.description}"
            for issue in rule_issues[:20]
        )
        return f"""
Review the project context below and return only high-confidence findings that are supported by the provided context.
Focus on real risks and actionable fixes. The rule engine already found {len(rule_issues)} issues.
Return JSON only using the same issue schema as the file review endpoint.

Context source: {context_label}

Known rule findings:
{rule_text or "- none"}

Project context:
{context_text}
""".strip()
