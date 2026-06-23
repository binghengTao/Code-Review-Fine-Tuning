"""RAG 索引、检索和降级存储服务。

V1/V2 演示环境不一定安装完整向量数据库或 embedding 服务，所以这里采用
“确定性 hash embedding + Chroma + JSONL fallback”的组合：有 Chroma 时写入
持久化向量库；Chroma 不可用时仍保留 JSONL，可让上传、问答和审核闭环继续跑通。
"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass
from hashlib import blake2b
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.database import CodeChunk, CodeFile

logger = logging.getLogger(__name__)


@dataclass
class RetrievedContext:
    """一次检索命中的代码片段。

    line 范围用于前端定位，score 用于解释排序，content 则直接进入问答/审核 prompt。
    """
    file_path: str
    start_line: int
    end_line: int
    score: float
    content: str


def _tokenize(text: str) -> list[str]:
    """面向代码和中文说明的简易分词。

    这里不追求 NLP 精度，只保证变量名、函数名、中文规则说明和符号都能进入
    hash embedding，便于离线演示时仍有基本召回能力。
    """
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+|\S", text.lower())


def embed_text(text: str, dimensions: int = 384) -> list[float]:
    # Deterministic hash embeddings keep the demo fully offline. They are not a
    # semantic model replacement, but they let upload/RAG/review flows work
    # before a bge/Qwen embedding service is installed.
    vector = [0.0] * dimensions
    for token in _tokenize(text)[:4000]:
        digest = blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "little") % dimensions
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def cosine(left: list[float], right: list[float]) -> float:
    """计算两个归一化向量的余弦相似度，用于 JSONL fallback 排序。"""
    return sum(a * b for a, b in zip(left, right))


def chunk_code(content: str, language: str, max_lines: int = 80, overlap: int = 12) -> list[dict]:
    """将源码切成适合检索的片段。

    优先按函数/类边界切块，能让回答引用到“某个函数附近”的上下文；无法识别
    结构时退化为固定行窗口，并保留 overlap 避免关键逻辑被硬切断。
    """
    lines = content.splitlines()
    if not lines:
        return []

    # Prefer function/class boundaries so retrieved chunks are explainable in
    # the UI. The line-window fallback keeps unsupported languages usable.
    symbol_pattern = re.compile(
        r"^\s*(?:async\s+def|def|class|function|export\s+function|public\s+class|private\s+class)\s+([A-Za-z_][A-Za-z0-9_]*)"
    )
    starts = [0]
    for idx, line in enumerate(lines):
        if symbol_pattern.search(line) and idx not in starts:
            starts.append(idx)
    starts = sorted(set(starts))

    chunks: list[dict] = []
    for block_index, start in enumerate(starts):
        end_limit = starts[block_index + 1] if block_index + 1 < len(starts) else len(lines)
        cursor = start
        while cursor < end_limit:
            end = min(cursor + max_lines, end_limit)
            segment = "\n".join(lines[cursor:end])
            symbol = None
            for line in lines[start : min(start + 5, len(lines))]:
                match = symbol_pattern.search(line)
                if match:
                    symbol = match.group(1)
                    break
            chunks.append(
                {
                    "symbol_name": symbol,
                    "start_line": cursor + 1,
                    "end_line": end,
                    "content": segment,
                    "language": language,
                }
            )
            if end >= end_limit:
                break
            cursor = max(end - overlap, cursor + 1)
    return chunks


class RagService:
    """管理一个项目的代码索引生命周期。"""

    def __init__(self, db: Session | None):
        self.db = db
        self._chroma_available: bool | None = None

    def build_project_index(self, project_id: str) -> tuple[int, str, list[str]]:
        """重建某个项目的 RAG 索引。

        每次构建都会先清理旧 CodeChunk，避免用户重新上传或重复构建后出现
        旧片段和新片段混在一起的问题。
        """
        files = list(self.db.scalars(select(CodeFile).where(CodeFile.project_id == project_id)).all())
        self.db.execute(delete(CodeChunk).where(CodeChunk.project_id == project_id))
        self.db.flush()

        records: list[dict] = []
        for file in files:
            for chunk in chunk_code(file.content, file.language):
                embedding_id = f"{project_id}:{uuid4()}"
                db_chunk = CodeChunk(
                    project_id=project_id,
                    file_id=file.id,
                    symbol_name=chunk["symbol_name"],
                    start_line=chunk["start_line"],
                    end_line=chunk["end_line"],
                    embedding_id=embedding_id,
                    content=chunk["content"],
                )
                self.db.add(db_chunk)
                records.append(
                    {
                        "id": embedding_id,
                        "document": chunk["content"],
                        "embedding": embed_text(chunk["content"]),
                        "metadata": {
                            "project_id": project_id,
                            "file_id": file.id,
                            "file_path": file.file_path,
                            "language": file.language,
                            "symbol_name": chunk["symbol_name"] or "",
                            "start_line": chunk["start_line"],
                            "end_line": chunk["end_line"],
                        },
                    }
                )

        vector_store, warnings = self._write_vector_store(project_id, records)
        self.db.commit()
        return len(records), vector_store, warnings

    def query(self, project_id: str, question: str, top_k: int = 5) -> list[RetrievedContext]:
        """检索与问题最相关的代码片段。

        正常路径先查 Chroma；如果 Chroma 查询失败、返回空结果或本地未安装，
        会降级到 JSONL fallback，并通过日志留下可观测原因。
        """
        query_embedding = embed_text(question)
        if self._can_use_chroma():
            try:
                collection = self._get_collection(project_id)
                result = collection.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k,
                    include=["documents", "metadatas", "distances"],
                )
                contexts: list[RetrievedContext] = []
                documents = result.get("documents", [[]])[0]
                metadatas = result.get("metadatas", [[]])[0]
                distances = result.get("distances", [[]])[0]
                for document, metadata, distance in zip(documents, metadatas, distances):
                    contexts.append(
                        RetrievedContext(
                            file_path=str(metadata.get("file_path", "")),
                            start_line=int(metadata.get("start_line", 1)),
                            end_line=int(metadata.get("end_line", 1)),
                            score=max(0.0, 1.0 - float(distance)),
                            content=document,
                        )
                    )
                if contexts:
                    return contexts
                logger.info("Chroma returned no contexts for project %s, trying JSONL fallback.", project_id)
            except Exception as exc:
                logger.warning("Chroma query failed for project %s, falling back to JSONL: %s", project_id, exc)
        return self._query_fallback(project_id, query_embedding, top_k)

    def delete_project_index(self, project_id: str) -> list[str]:
        """删除项目关联的向量库集合和 JSONL fallback 文件。"""
        warnings: list[str] = []
        fallback_path = self._fallback_path(project_id)
        if fallback_path.exists():
            fallback_path.unlink()
        if self._can_use_chroma():
            try:
                self._client().delete_collection(name=f"project_{project_id}")
            except Exception as exc:
                warnings.append(f"Chroma 索引清理失败或不存在: {exc}")
                logger.info("Chroma collection cleanup skipped for %s: %s", project_id, exc)
        return warnings

    def _write_vector_store(self, project_id: str, records: list[dict]) -> tuple[str, list[str]]:
        """把切块记录写入可用的向量存储。

        JSONL 是无条件写入的保险副本；Chroma 是优先检索后端。这样即便现场
        Chroma 依赖损坏，也不会让演示从“项目上传”阶段就中断。
        """
        warnings: list[str] = []
        # Always keep a JSONL copy. If Chroma becomes unavailable after build,
        # the demo can still answer from the deterministic local fallback.
        fallback_path = self._fallback_path(project_id)
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        fallback_path.write_text(
            "\n".join(json.dumps(record, ensure_ascii=False) for record in records),
            encoding="utf-8",
        )

        if self._can_use_chroma():
            try:
                client = self._client()
                try:
                    client.delete_collection(name=f"project_{project_id}")
                except Exception as exc:
                    logger.info("No existing Chroma collection to delete for %s: %s", project_id, exc)
                collection = self._get_collection(project_id)
                if records:
                    collection.add(
                        ids=[record["id"] for record in records],
                        documents=[record["document"] for record in records],
                        metadatas=[record["metadata"] for record in records],
                        embeddings=[record["embedding"] for record in records],
                    )
                return "chroma", warnings
            except Exception as exc:
                self._chroma_available = False
                warnings.append(f"Chroma 写入失败，已降级到 JSONL fallback: {exc}")
                logger.warning("Chroma write failed for project %s: %s", project_id, exc)
        else:
            warnings.append("Chroma 不可用，已使用 JSONL fallback。")
        return "jsonl-fallback", warnings

    def _query_fallback(
        self, project_id: str, query_embedding: list[float], top_k: int
    ) -> list[RetrievedContext]:
        """在 Chroma 不可用时从 JSONL 保险副本中做相似度检索。"""
        path = self._fallback_path(project_id)
        if not path.exists():
            return []
        scored: list[tuple[float, dict]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                scored.append((cosine(query_embedding, record["embedding"]), record))
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                logger.warning("Skipping broken RAG fallback record in %s: %s", path, exc)
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            RetrievedContext(
                file_path=record["metadata"]["file_path"],
                start_line=record["metadata"]["start_line"],
                end_line=record["metadata"]["end_line"],
                score=score,
                content=record["document"],
            )
            for score, record in scored[:top_k]
        ]

    def _fallback_path(self, project_id: str) -> Path:
        """统一生成 fallback 文件路径，便于构建、查询和删除复用。"""
        return settings.workspace_path / "chroma_fallback" / f"{project_id}.jsonl"

    def _can_use_chroma(self) -> bool:
        """懒检测 Chroma 是否可用，并缓存检测结果避免每次 query 都 import。"""
        if self._chroma_available is not None:
            return self._chroma_available
        try:
            import chromadb  # noqa: F401

            self._chroma_available = True
        except Exception:
            self._chroma_available = False
        return self._chroma_available

    def _client(self):
        """创建 Chroma 持久化客户端，目录由 settings 统一管理。"""
        import chromadb

        settings.chroma_path.mkdir(parents=True, exist_ok=True)
        return chromadb.PersistentClient(path=str(settings.chroma_path))

    def _get_collection(self, project_id: str):
        """按项目隔离 Chroma collection，避免不同上传项目互相污染检索结果。"""
        return self._client().get_or_create_collection(
            name=f"project_{project_id}", metadata={"hnsw:space": "cosine"}
        )
