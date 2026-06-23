"""Project upload, tree reconstruction, and cleanup services."""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.database import CodeFile, Project
from app.schemas import TreeNode
from app.services.rag_service import RagService
from app.utils.files import (
    CodeFilePayload,
    build_tree,
    ensure_clean_dir,
    language_summary,
    safe_extract_zip,
    scan_code_files,
)

logger = logging.getLogger(__name__)


class ProjectService:
    """Keep database state, source trees, and upload archives in sync."""

    def __init__(self, db: Session):
        self.db = db

    async def upload_project(self, upload: UploadFile) -> Project:
        if not upload.filename or not upload.filename.lower().endswith(".zip"):
            raise ValueError("Only .zip project uploads are supported.")

        project_id = str(uuid4())
        workspace = settings.workspace_path
        upload_dir = workspace / "uploads"
        project_root = workspace / "projects" / project_id
        source_dir = project_root / "source"
        upload_dir.mkdir(parents=True, exist_ok=True)
        ensure_clean_dir(source_dir)

        upload_path = upload_dir / f"{project_id}_{Path(upload.filename).name}"
        try:
            with upload_path.open("wb") as target:
                while chunk := await upload.read(1024 * 1024):
                    target.write(chunk)

            safe_extract_zip(upload_path, source_dir)
            scanned_files = scan_code_files(source_dir)
            dominant_language, stats, total_lines = language_summary(scanned_files)

            project = Project(
                id=project_id,
                name=Path(upload.filename).stem,
                upload_path=str(upload_path),
                source_path=str(source_dir),
                language=dominant_language,
                status="parsed",
                file_count=len(scanned_files),
                line_count=total_lines,
                language_stats=stats,
            )
            self.db.add(project)
            self.db.flush()

            for file in scanned_files:
                self.db.add(
                    CodeFile(
                        project_id=project.id,
                        file_path=file.file_path,
                        language=file.language,
                        content=file.content,
                        line_count=file.line_count,
                    )
                )

            self.db.commit()
            self.db.refresh(project)
            return project
        except Exception:
            self.db.rollback()
            self._remove_workspace_file(upload_path, workspace / "uploads")
            self._remove_workspace_dir(project_root, workspace / "projects")
            raise

    def list_projects(self) -> list[Project]:
        return list(self.db.scalars(select(Project).order_by(Project.created_at.desc())).all())

    def get_project(self, project_id: str) -> Project | None:
        return self.db.get(Project, project_id)

    def get_project_or_raise(self, project_id: str) -> Project:
        project = self.get_project(project_id)
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        return project

    def get_tree(self, project_id: str) -> list[TreeNode]:
        self.get_project_or_raise(project_id)
        files = list(self.db.scalars(select(CodeFile).where(CodeFile.project_id == project_id)).all())
        payloads = [
            CodeFilePayload(
                file_path=item.file_path,
                language=item.language,
                content=item.content,
                line_count=item.line_count,
            )
            for item in files
        ]
        return build_tree(payloads)

    def delete_project(self, project_id: str) -> None:
        project = self.get_project_or_raise(project_id)
        RagService(self.db).delete_project_index(project_id)
        upload_path = Path(project.upload_path)
        project_root = Path(project.source_path).parent
        self.db.delete(project)
        self.db.commit()
        self._remove_workspace_file(upload_path, settings.workspace_path / "uploads")
        self._remove_workspace_dir(project_root, settings.workspace_path / "projects")

    def _remove_workspace_file(self, target: Path, allowed_root: Path) -> None:
        try:
            resolved_target = target.resolve(strict=False)
            resolved_root = allowed_root.resolve(strict=False)
            if not target.exists():
                return
            if resolved_root not in resolved_target.parents:
                logger.warning("Skipped unsafe file cleanup outside workspace root: %s", target)
                return
            target.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Failed to remove workspace file %s: %s", target, exc)

    def _remove_workspace_dir(self, target: Path, allowed_root: Path) -> None:
        try:
            resolved_target = target.resolve(strict=False)
            resolved_root = allowed_root.resolve(strict=False)
            if not target.exists():
                return
            if resolved_root not in resolved_target.parents and resolved_target != resolved_root:
                logger.warning("Skipped unsafe directory cleanup outside workspace root: %s", target)
                return
            shutil.rmtree(target, ignore_errors=False)
        except FileNotFoundError:
            return
        except Exception as exc:
            logger.warning("Failed to remove workspace directory %s: %s", target, exc)
