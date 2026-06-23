"""RAG build and question-answering routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas import RagBuildOut, RagContext, RagQueryIn, RagQueryOut
from app.services.model_service import model_service
from app.services.project_service import ProjectService
from app.services.rag_service import RagService

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/build/{project_id}", response_model=RagBuildOut)
def build_rag(project_id: str, db: Session = Depends(get_db)):
    try:
        ProjectService(db).get_project_or_raise(project_id)
        count, store, warnings = RagService(db).build_project_index(project_id)
        message = (
            "RAG index built successfully."
            if store == "chroma"
            else "RAG index built with local JSONL fallback."
        )
        return RagBuildOut(
            project_id=project_id,
            chunk_count=count,
            vector_store=store,
            message=message,
            warnings=warnings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/query", response_model=RagQueryOut)
async def query_rag(payload: RagQueryIn, db: Session = Depends(get_db)):
    try:
        ProjectService(db).get_project_or_raise(payload.project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    rag_service = RagService(db)
    contexts = rag_service.query(payload.project_id, payload.question, payload.top_k)
    if not contexts:
        rag_service.build_project_index(payload.project_id)
        contexts = rag_service.query(payload.project_id, payload.question, payload.top_k)

    context_text = "\n\n".join(
        f"{item.file_path}:{item.start_line}-{item.end_line}\n{item.content}" for item in contexts
    )
    prompt = f"""
Answer the question using only the retrieved project context below.
If the context is insufficient, say exactly what is missing.

Question: {payload.question}

Context:
{context_text}
""".strip()
    model_result = await model_service.generate(prompt, payload.model_version)
    return RagQueryOut(
        answer=model_result.text,
        contexts=[RagContext(**item.__dict__) for item in contexts],
        model=model_result.model,
    )
