from __future__ import annotations

import zipfile
from pathlib import Path
from uuid import uuid4

import pytest

from app.utils.diff import is_valid_unified_diff, unified_diff
from app.utils.files import safe_extract_zip, scan_code_files


def runtime_dir() -> Path:
    path = Path(__file__).resolve().parents[1] / ".test-tmp" / str(uuid4())
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_safe_extract_rejects_zip_slip():
    tmp_path = runtime_dir()
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../evil.py", "print('bad')")
    with pytest.raises(ValueError):
        safe_extract_zip(archive, tmp_path / "out")


def test_scan_code_files_filters_node_modules():
    tmp_path = runtime_dir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "skip.py").write_text("print('skip')", encoding="utf-8")
    (tmp_path / "app.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    files = scan_code_files(tmp_path)
    assert [item.file_path for item in files] == ["app.py"]


def test_project_tree_payload_uses_explicit_dataclass():
    from app.utils.files import CodeFilePayload, build_tree

    tree = build_tree(
        [
            CodeFilePayload(
                file_path="src/app.py",
                language="python",
                content="print('ok')",
                line_count=1,
            )
        ]
    )
    assert tree[0].name == "src"
    assert tree[0].children[0].path == "src/app.py"


def test_unified_diff_validator():
    diff = unified_diff("app.py", "def f():\n    return 1\n", "def f():\n    return 2\n")
    assert is_valid_unified_diff(diff)
