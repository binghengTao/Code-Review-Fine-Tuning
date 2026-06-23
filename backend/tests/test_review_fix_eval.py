from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import zipfile

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.config import settings
from app.models.database import CodeFile, ModelVersion, Project, ReviewIssue
from app.schemas import EvalRunIn, FixIssueIn, ReviewIssueOut
from app.services.fix_service import fix_service
from app.services.model_service import ModelExecutionResult, ModelExecutionTarget
from app.services.project_service import ProjectService
from app.services.review_service import ReviewService
from app.services.eval_service import EvalService


def runtime_dir() -> Path:
    path = Path(__file__).resolve().parents[1] / ".test-tmp" / str(uuid4())
    path.mkdir(parents=True, exist_ok=True)
    return path


def sqlite_session():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def make_project(
    session,
    *,
    project_id: str | None = None,
    file_path: str = "app.py",
    language: str = "python",
    content: str = "def divide(a, b):\n    return a / b\n",
    upload_path: str = "",
    source_path: str = "",
) -> Project:
    project = Project(
        id=project_id or str(uuid4()),
        name="demo",
        upload_path=upload_path,
        source_path=source_path,
        language=language,
        status="parsed",
        file_count=1,
        line_count=len(content.splitlines()),
        language_stats={language: 1},
    )
    session.add(project)
    session.flush()
    session.add(
        CodeFile(
            project_id=project.id,
            file_path=file_path,
            language=language,
            content=content,
            line_count=len(content.splitlines()),
        )
    )
    session.commit()
    session.refresh(project)
    return project


def test_review_file_returns_merged_rule_findings_when_model_has_no_json(monkeypatch):
    async def fake_generate(prompt: str, requested_model: str | ModelExecutionTarget | None = None):
        return ModelExecutionResult(
            text="adapter unavailable",
            model="offline-rule-engine",
            execution_backend="offline",
        )

    monkeypatch.setattr("app.services.review_service.model_service.generate", fake_generate)
    service = ReviewService(sqlite_session())

    result = asyncio.run(
        service.review_file(
            SimpleNamespace(
                file_path="app.py",
                language="python",
                content="def divide(a, b):\n    return a / b\n",
                model_version=None,
            )
        )
    )

    assert result.model == "offline-rule-engine"
    assert result.summary == "Found 1 issues: 0 high, 1 medium, 0 low."
    assert result.issues[0].title == "Division is missing a zero guard"


def test_fix_issue_returns_message_when_no_known_patch():
    issue = ReviewIssueOut(
        file="app.py",
        line=1,
        risk="low",
        type="style",
        title="Naming is unclear",
        description="Variable names are too short.",
        suggestion="Use a more descriptive variable name.",
    )
    result = fix_service.fix_issue(FixIssueIn(issue=issue, original_code="x = 1\n"))
    assert result.diff_patch == ""
    assert result.message


def test_project_review_merges_model_issues_and_persists_merged_result(monkeypatch):
    session = sqlite_session()
    project = make_project(session)

    async def fake_generate(prompt: str, requested_model: str | ModelExecutionTarget | None = None):
        return ModelExecutionResult(
            text=(
                '{"issues":[{"file":"app.py","line":1,"risk":"low","type":"style",'
                '"title":"Model finding","description":"extra context",'
                '"suggestion":"rename symbol"}]}'
            ),
            model="ollama:qwen",
            execution_backend="ollama",
        )

    monkeypatch.setattr("app.services.review_service.model_service.generate", fake_generate)

    result = asyncio.run(ReviewService(session).review_project(project.id, use_rag=False))

    assert len(result.issues) == 2
    assert {issue.title for issue in result.issues} == {
        "Division is missing a zero guard",
        "Model finding",
    }
    stored = list(session.scalars(select(ReviewIssue).where(ReviewIssue.task_id == result.task_id)).all())
    assert len(stored) == 2


def test_review_project_rejects_missing_project_before_task_creation():
    session = sqlite_session()
    service = ReviewService(session)

    try:
        asyncio.run(service.review_project("missing-project", use_rag=False))
    except ValueError as exc:
        assert str(exc) == "Project not found: missing-project"
    else:
        raise AssertionError("Expected missing project to raise ValueError")

    assert session.query(ReviewIssue).count() == 0
    assert session.query(Project).count() == 0


def test_eval_metrics_require_type_match(monkeypatch):
    async def fake_compute(self, project_id: str, model_version=None, use_rag: bool = True):
        return SimpleNamespace(
            issues=[
                ReviewIssueOut(
                    file="app.py",
                    line=1,
                    risk="low",
                    type="style",
                    title="Style finding",
                    description="",
                    suggestion="",
                )
            ],
            model="offline-rule-engine",
            execution_backend="offline",
            adapter_service_ready=None,
            adapter_status_message=None,
        )

    monkeypatch.setattr(ReviewService, "compute_project_review", fake_compute)

    result = asyncio.run(
        EvalService(sqlite_session()).run_eval(EvalRunIn(dataset_name="code_review_eval", limit=1))
    )
    assert result.metrics["matched_type_rate"] == 0
    assert result.metrics["miss_count"] == 1
    assert result.metrics["false_positive_count"] == 1


def test_eval_uses_project_review_path_and_preserves_rag_flag(monkeypatch):
    calls: list[tuple[str, bool]] = []

    async def fake_compute(self, project_id: str, model_version=None, use_rag: bool = True):
        calls.append((project_id, use_rag))
        project = self.db.get(Project, project_id)
        assert project is not None
        assert self.db.scalars(select(CodeFile).where(CodeFile.project_id == project_id)).first() is not None
        return SimpleNamespace(
            issues=[],
            model="offline-rule-engine",
            execution_backend="offline",
            adapter_service_ready=None,
            adapter_status_message=None,
        )

    monkeypatch.setattr(ReviewService, "compute_project_review", fake_compute)

    session = sqlite_session()
    asyncio.run(EvalService(session).run_eval(EvalRunIn(model_version="rag", dataset_name="code_review_eval", limit=1)))
    asyncio.run(EvalService(session).run_eval(EvalRunIn(model_version="base", dataset_name="code_review_eval", limit=1)))

    assert calls[0][1] is True
    assert calls[1][1] is False
    assert session.query(Project).count() == 0


def test_eval_suite_marks_registered_sft_adapter(monkeypatch):
    async def fake_compute(self, project_id: str, model_version=None, use_rag: bool = True):
        assert isinstance(model_version, ModelExecutionTarget)
        return SimpleNamespace(
            issues=[
                ReviewIssueOut(
                    file="app.py",
                    line=1,
                    risk="medium",
                    type="bug",
                    title="bug",
                    description="",
                    suggestion="",
                    diff_patch="--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-old\n+new\n",
                )
            ],
            model=f"adapter-unavailable:{model_version.runtime_model}",
            execution_backend="adapter-unavailable",
            adapter_service_ready=False,
            adapter_status_message="LoRA service unavailable",
        )

    monkeypatch.setattr(ReviewService, "compute_project_review", fake_compute)
    session = sqlite_session()
    session.add(
        ModelVersion(
            name="Qwen2.5-Coder-1.5B-SFT-QLoRA",
            base_model="Qwen/Qwen2.5-Coder-1.5B-Instruct",
            adapter_path="finetune/outputs/qwen25-coder-1.5b-sft-lora",
            train_method="sft",
            dataset_size=420,
        )
    )
    session.commit()

    results = asyncio.run(EvalService(session).run_suite("code_review_eval", ["base", "sft"], limit=1))
    base, sft = results
    assert base.metrics["adapter_registered"] is False
    assert sft.metrics["adapter_registered"] is True
    assert sft.metrics["target_runtime_model"] == "Qwen2.5-Coder-1.5B-SFT-QLoRA"
    assert sft.metrics["execution_backend"] == "adapter-unavailable"
    assert sft.metrics["adapter_service_ready"] is False


def test_eval_suite_supports_pt_orpo_kto_adapters(monkeypatch):
    async def fake_compute(self, project_id: str, model_version=None, use_rag: bool = True):
        return SimpleNamespace(
            issues=[
                ReviewIssueOut(
                    file="app.py",
                    line=1,
                    risk="medium",
                    type="bug",
                    title="bug",
                    description="",
                    suggestion="",
                )
            ],
            model="offline-rule-engine",
            execution_backend="offline",
            adapter_service_ready=None,
            adapter_status_message=None,
        )

    monkeypatch.setattr(ReviewService, "compute_project_review", fake_compute)
    session = sqlite_session()
    for method in ("pt", "orpo", "kto"):
        session.add(
            ModelVersion(
                name=f"Qwen2.5-Coder-1.5B-{method.upper()}-QLoRA",
                base_model="Qwen/Qwen2.5-Coder-1.5B-Instruct",
                adapter_path=f"finetune/outputs/qwen25-coder-1.5b-{method}-lora",
                train_method=method,
                dataset_size=100,
            )
        )
    session.commit()

    results = asyncio.run(
        EvalService(session).run_suite("code_review_eval", ["pt", "orpo_rag", "kto_rag"], limit=1)
    )
    by_method = {item.metrics["train_method"]: item for item in results}
    assert by_method["pt"].metrics["adapter_registered"] is True
    assert by_method["orpo"].metrics["uses_rag"] is True
    assert by_method["kto"].metrics["adapter_registered"] is True


def test_upload_project_cleans_up_zip_and_directory_on_failure(monkeypatch):
    tmp_path = runtime_dir()
    workspace = tmp_path / "workspace"
    old_workspace_dir = settings.workspace_dir
    settings.workspace_dir = workspace
    try:
        zip_path = tmp_path / "demo.zip"
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("app.py", "print('ok')\n")

        class UploadStub:
            filename = "demo.zip"

            def __init__(self, data: bytes):
                self._data = data
                self._offset = 0

            async def read(self, size: int = -1):
                if self._offset >= len(self._data):
                    return b""
                if size < 0:
                    chunk = self._data[self._offset :]
                    self._offset = len(self._data)
                    return chunk
                chunk = self._data[self._offset : self._offset + size]
                self._offset += len(chunk)
                return chunk

        def boom(path: Path):
            raise ValueError("scan failed")

        monkeypatch.setattr("app.services.project_service.scan_code_files", boom)

        service = ProjectService(sqlite_session())
        try:
            asyncio.run(service.upload_project(UploadStub(zip_path.read_bytes())))
        except ValueError as exc:
            assert str(exc) == "scan failed"
        else:
            raise AssertionError("Expected upload to fail")

        uploads = workspace / "uploads"
        projects = workspace / "projects"
        assert not uploads.exists() or not any(uploads.iterdir())
        assert not projects.exists() or not any(projects.iterdir())
    finally:
        settings.workspace_dir = old_workspace_dir


def test_delete_project_removes_uploaded_zip_and_source_dir():
    tmp_path = runtime_dir()
    workspace = tmp_path / "workspace"
    uploads_dir = workspace / "uploads"
    projects_dir = workspace / "projects"
    source_dir = projects_dir / "demo-project" / "source"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)
    upload_zip = uploads_dir / "demo.zip"
    upload_zip.write_bytes(b"zip")
    (source_dir / "app.py").write_text("print('ok')\n", encoding="utf-8")

    old_workspace_dir = settings.workspace_dir
    settings.workspace_dir = workspace
    try:
        session = sqlite_session()
        project = make_project(
            session,
            project_id="demo-project",
            upload_path=str(upload_zip),
            source_path=str(source_dir),
        )
        ProjectService(session).delete_project(project.id)
        assert not upload_zip.exists()
        assert not source_dir.parent.exists()
        assert session.get(Project, project.id) is None
    finally:
        settings.workspace_dir = old_workspace_dir
