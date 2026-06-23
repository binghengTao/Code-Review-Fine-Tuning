from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from app.services.rag_service import chunk_code, cosine, embed_text


def runtime_dir() -> Path:
    path = Path(__file__).resolve().parents[1] / ".test-tmp" / str(uuid4())
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_chunk_code_detects_python_symbols():
    chunks = chunk_code("def add(a, b):\n    return a + b\n\nclass Box:\n    pass\n", "python")
    assert len(chunks) >= 2
    assert chunks[0]["symbol_name"] == "add"


def test_embedding_similarity_prefers_related_text():
    query = embed_text("sql injection parameterized query")
    related = embed_text("use parameterized query to avoid sql injection")
    unrelated = embed_text("render vue component with props")
    assert cosine(query, related) > cosine(query, unrelated)


def test_fallback_query_skips_broken_records():
    from app.services import rag_service as module
    from app.services.rag_service import RagService

    tmp_path = runtime_dir()
    original_workspace = module.settings.workspace_dir
    module.settings.workspace_dir = tmp_path
    try:
        service = RagService(db=None)
        path = service._fallback_path("demo")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "\n".join(
                [
                    "{bad json",
                    json.dumps(
                        {
                            "embedding": embed_text("sql injection"),
                            "document": "cursor.execute(sql)",
                            "metadata": {
                                "file_path": "dao.py",
                                "start_line": 1,
                                "end_line": 1,
                            },
                        }
                    ),
                ]
            ),
            encoding="utf-8",
        )
        contexts = service.query("demo", "sql injection", top_k=3)
    finally:
        module.settings.workspace_dir = original_workspace
    assert len(contexts) == 1
    assert contexts[0].file_path == "dao.py"
