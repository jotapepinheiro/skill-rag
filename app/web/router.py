from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    Document,
    DocumentChunk,
    IngestionJob,
    ProcessingStatus,
    SourceType,
    TriggerType,
)
from app.db.session import get_session
from app.services.chunking import chunk_markdown
from app.services.firecrawl import FirecrawlClient
from app.services.ingestion import create_ingestion_job, load_file_and_hash, upsert_document
from app.services.markdown_clean import clean_markdown
from app.services.rag import RagService
from app.services.storage import discover_markdown_files, save_firecrawl_markdown
from app.tasks.workers import process_ingestion_job

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/ui", include_in_schema=False)
rag_service = RagService()
firecrawl_client = FirecrawlClient()


def _enqueue_job(job_id: str) -> None:
    process_ingestion_job.delay(job_id)


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, session: Session = Depends(get_session)):
    docs = session.execute(select(Document).order_by(Document.created_at.desc()).limit(10)).scalars().all()
    jobs = session.execute(select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(10)).scalars().all()

    doc_count = session.execute(select(func.count(Document.id))).scalar_one()
    chunk_count = session.execute(select(func.count(DocumentChunk.id))).scalar_one()
    status_counts = dict(
        session.execute(
            select(IngestionJob.status, func.count(IngestionJob.id)).group_by(IngestionJob.status)
        ).all()
    )

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "docs": [
                {
                    "id": str(d.id),
                    "source_type": d.source_type.value,
                    "status": d.status.value,
                    "source_uri": d.source_uri,
                    "content_path": d.content_path,
                }
                for d in docs
            ],
            "jobs": [
                {
                    "id": str(j.id),
                    "trigger_type": j.trigger_type.value,
                    "status": j.status.value,
                    "error": j.error,
                }
                for j in jobs
            ],
            "metrics": {
                "documents_total": doc_count,
                "chunks_total": chunk_count,
                "jobs_pending": status_counts.get(ProcessingStatus.pending, 0),
                "jobs_processing": status_counts.get(ProcessingStatus.processing, 0),
                "jobs_failed": status_counts.get(ProcessingStatus.failed, 0),
            },
        },
    )


@router.get("/search", response_class=HTMLResponse)
def search_page(request: Request):
    return templates.TemplateResponse(request, "search.html", {"query": "", "top_k": 5})


@router.post("/search", response_class=HTMLResponse)
async def search_submit(
    request: Request,
    query: str = Form(...),
    top_k: int = Form(5),
    session: Session = Depends(get_session),
):
    results = await rag_service.semantic_search(session, query=query, top_k=max(1, min(top_k, 30)))
    return templates.TemplateResponse(
        request, "_search_results.html", {"results": results, "query": query}
    )


@router.get("/ask", response_class=HTMLResponse)
def ask_page(request: Request):
    return templates.TemplateResponse(request, "ask.html", {})


@router.post("/ask", response_class=HTMLResponse)
async def ask_submit(
    request: Request,
    skill_id: str = Form(...),
    query: str = Form(...),
    top_k: int = Form(5),
    session: Session = Depends(get_session),
):
    contexts = await rag_service.semantic_search(session, query=query, top_k=max(1, min(top_k, 20)))
    answer = await rag_service.answer_with_context(skill_id, query, contexts)
    citations = [
        {
            "source_uri": c.get("source_uri"),
            "content_path": c.get("content_path"),
            "score": float(c.get("score", 0.0)),
        }
        for c in contexts
    ]
    return templates.TemplateResponse(
        request, "_ask_answer.html", {"answer": answer, "citations": citations}
    )


@router.get("/documents/{doc_id}", response_class=HTMLResponse)
def document_preview(
    request: Request,
    doc_id: str,
    include_chunks: int = 0,
    session: Session = Depends(get_session),
):
    try:
        parsed = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Document id inválido") from exc

    doc = session.execute(select(Document).where(Document.id == parsed)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")

    path = Path(doc.content_path)
    raw = path.read_text(encoding="utf-8") if path.exists() else ""
    cleaned = clean_markdown(raw)

    chunks: list[dict] = []
    if include_chunks and cleaned:
        pieces = chunk_markdown(cleaned, max_chars=settings.chunk_size, overlap=settings.chunk_overlap)
        filtered = [p for p in pieces if len(p.strip()) >= settings.min_chunk_chars]
        pieces = filtered or pieces
        chunks = [{"index": i, "length": len(p), "text": p} for i, p in enumerate(pieces)]

    return templates.TemplateResponse(
        request,
        "document.html",
        {
            "doc": {
                "document_id": str(doc.id),
                "source_type": doc.source_type.value,
                "source_uri": doc.source_uri,
                "raw_chars": len(raw),
                "cleaned_chars": len(cleaned),
                "cleaned": cleaned,
                "chunks": chunks,
                "chunk_count": len(chunks),
            },
        },
    )


@router.get("/ingest", response_class=HTMLResponse)
def ingest_page(request: Request):
    return templates.TemplateResponse(request, "ingest.html", {})


@router.post("/ingest/scan", response_class=HTMLResponse)
def ingest_scan(request: Request, force: int = 0, session: Session = Depends(get_session)):
    queued: list[str] = []
    skipped = 0
    for file in discover_markdown_files():
        raw, content_hash = load_file_and_hash(file)
        if not raw.strip():
            skipped += 1
            continue
        result = upsert_document(
            session,
            source_type=SourceType.local,
            source_uri=None,
            content_path=str(file.resolve()),
            content_hash=content_hash,
        )
        if not force and not result.changed and result.document.status == ProcessingStatus.completed:
            skipped += 1
            continue
        job = create_ingestion_job(
            session,
            trigger_type=TriggerType.watcher,
            payload={"file": str(file.resolve()), "mode": "ui_scan"},
            document_id=result.document.id,
        )
        queued.append(str(job.id))

    session.commit()
    for jid in queued:
        _enqueue_job(jid)

    return templates.TemplateResponse(
        request,
        "_ingest_result.html",
        {"result": {"queued_jobs": len(queued), "skipped": skipped, "job_ids": queued}},
    )


@router.post("/ingest/manual", response_class=HTMLResponse)
async def ingest_manual(
    request: Request,
    url: str = Form(...),
    session: Session = Depends(get_session),
):
    try:
        result = await firecrawl_client.scrape_url(url)
    except Exception as exc:  # noqa: BLE001
        return HTMLResponse(
            f'<div class="chip err" style="margin-top:0.75rem">erro: {exc}</div>',
            status_code=200,
        )

    file_path = save_firecrawl_markdown(
        url=result.url,
        markdown=result.markdown,
        title=result.title,
        description=result.description,
    )
    raw, content_hash = load_file_and_hash(file_path)
    upsert = upsert_document(
        session,
        source_type=SourceType.firecrawl,
        source_uri=result.url,
        content_path=str(file_path.resolve()),
        content_hash=content_hash,
    )

    queued: list[str] = []
    if upsert.changed:
        job = create_ingestion_job(
            session,
            trigger_type=TriggerType.manual,
            payload={"url": result.url, "file": str(file_path.resolve()), "size": len(raw)},
            document_id=upsert.document.id,
        )
        queued.append(str(job.id))
    session.commit()
    for jid in queued:
        _enqueue_job(jid)

    return templates.TemplateResponse(
        request,
        "_ingest_result.html",
        {"result": {"queued_jobs": len(queued), "skipped": 0 if queued else 1, "job_ids": queued}},
    )


@router.get("", include_in_schema=False)
def ui_redirect():
    return RedirectResponse(url="/ui/")
