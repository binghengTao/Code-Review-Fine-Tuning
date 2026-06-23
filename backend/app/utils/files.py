"""文件系统工具：安全解压、代码扫描、语言统计和目录树构建。

上传的代码包属于不可信输入，因此这里的工具函数都偏保守：跳过依赖/构建目录、
限制单文件大小、尽量兼容编码，但不执行任何用户代码。
"""

from __future__ import annotations

import os
import shutil
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.schemas import TreeNode


IGNORED_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    "target",
    ".venv",
    "venv",
}

CODE_EXTENSIONS = {
    ".py": "python",
    ".java": "java",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".vue": "vue",
    ".go": "go",
    ".rs": "rust",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".c": "c",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".kt": "kotlin",
    ".sql": "sql",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".md": "markdown",
}


@dataclass
class CodeFilePayload:
    """扫描阶段的轻量文件载体，避免 utils 层直接依赖 ORM 模型。"""
    file_path: str
    language: str
    content: str
    line_count: int


def ensure_clean_dir(path: Path) -> None:
    """确保目标目录是空目录，供每次上传创建隔离源码目录使用。"""
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def safe_extract_zip(zip_path: Path, target_dir: Path) -> None:
    """安全解压 zip 文件。

    核心防线是 resolve 后确认目标路径仍在 target_dir 内，拦截 ../ 这类路径穿越；
    同时跳过 node_modules、dist、.git 等目录，减少无用索引和敏感历史文件进入系统。
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    root = target_dir.resolve()
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for member in archive.infolist():
                member_name = member.filename.replace("\\", "/")
                if not member_name or member_name.endswith("/"):
                    continue
                destination = (target_dir / member_name).resolve()
                if root not in destination.parents and destination != root:
                    raise ValueError(f"Unsafe zip path detected: {member.filename}")
                if any(part in IGNORED_DIRS for part in Path(member_name).parts):
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, destination.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile:
        raise ValueError("The uploaded file is not a valid zip archive.")


def classify_language(path: Path) -> str | None:
    """根据扩展名识别语言；未知类型不进入代码审核/索引流程。"""
    return CODE_EXTENSIONS.get(path.suffix.lower())


def read_text_best_effort(path: Path) -> str:
    """用常见编码依次读取源码，最后用 ignore 保底避免单个文件阻断上传。"""
    for encoding in ("utf-8", "utf-8-sig", "gbk", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def scan_code_files(source_root: Path, max_file_size: int = 512_000) -> list[CodeFilePayload]:
    """递归扫描可审核源码文件。

    max_file_size 用来过滤压缩后的超大文件或生成产物，避免一次上传拖垮解析、
    RAG 切块和前端目录树渲染。
    """
    results: list[CodeFilePayload] = []
    for current_root, dirs, files in os.walk(source_root):
        dirs[:] = [directory for directory in dirs if directory not in IGNORED_DIRS]
        for filename in files:
            full_path = Path(current_root) / filename
            language = classify_language(full_path)
            if not language or full_path.stat().st_size > max_file_size:
                continue
            content = read_text_best_effort(full_path)
            relative = full_path.relative_to(source_root).as_posix()
            line_count = len(content.splitlines())
            results.append(CodeFilePayload(relative, language, content, line_count))
    results.sort(key=lambda item: item.file_path)
    return results


def language_summary(files: list[CodeFilePayload]) -> tuple[str | None, dict[str, int], int]:
    """统计主语言、各语言文件数和总代码行数，用于项目卡片展示。"""
    counter = Counter(file.language for file in files)
    dominant = counter.most_common(1)[0][0] if counter else None
    return dominant, dict(counter), sum(file.line_count for file in files)


def build_tree(files: list[CodeFilePayload]) -> list[TreeNode]:
    """把相对路径列表转换成稳定排序的树结构，供 Element Plus Tree 展示。"""
    root: dict[str, dict] = {}
    metadata: dict[str, CodeFilePayload] = {file.file_path: file for file in files}
    for file in files:
        cursor = root
        parts = file.file_path.split("/")
        for part in parts:
            cursor = cursor.setdefault(part, {})

    def convert(name: str, path: str, node: dict) -> TreeNode:
        if path in metadata:
            file = metadata[path]
            return TreeNode(
                name=name,
                path=path,
                type="file",
                language=file.language,
                line_count=file.line_count,
            )
        children = [
            convert(child_name, f"{path}/{child_name}" if path else child_name, child_node)
            for child_name, child_node in sorted(node.items())
        ]
        return TreeNode(name=name, path=path, type="directory", children=children)

    return [convert(name, name, node) for name, node in sorted(root.items())]
