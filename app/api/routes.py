from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, IngestionJob, ProcessingStatus, SourceType, TriggerType
from app.db.session import get_session
from app.schemas.common import DocumentResponse, HealthResponse, IngestionJobResponse
from app.schemas.ingestion import FirecrawlWebhookRequest, IngestionTriggerResponse, ManualIngestionRequest
from app.schemas.search import SearchRequest, SearchResponse
from app.schemas.skills import SkillAskRequest, SkillAskResponse
from app.core.config import settings
from app.services.chunking import chunk_markdown
from app.services.firecrawl import FirecrawlClient, extract_markdown_from_webhook
from app.services.ingestion import create_ingestion_job, load_file_and_hash, upsert_document
from app.services.markdown_clean import clean_markdown
from app.services.rag import RagService
from app.services.storage import discover_markdown_files, save_firecrawl_markdown
from app.tasks.workers import process_ingestion_job

router = APIRouter(prefix="/v1")
rag_service = RagService()
firecrawl_client = FirecrawlClient()


def _enqueue_job(job_id: str) -> None:
    process_ingestion_job.delay(job_id)


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.post("/ingestion/local/scan", response_model=IngestionTriggerResponse)
def ingestion_local_scan(
    force_reindex: bool = False,
    session: Session = Depends(get_session),
) -> IngestionTriggerResponse:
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
        if not force_reindex and not result.changed and result.document.status == ProcessingStatus.completed:
            skipped += 1
            continue

        job = create_ingestion_job(
            session,
            trigger_type=TriggerType.watcher,
            payload={
                "file": str(file.resolve()),
                "mode": (
                    "force_reindex"
                    if force_reindex
                    else ("new_or_changed" if result.changed else "retry_non_completed")
                ),
            },
            document_id=result.document.id,
        )
        queued.append(str(job.id))

    session.commit()

    for job_id in queued:
        _enqueue_job(job_id)

    return IngestionTriggerResponse(queued_jobs=len(queued), skipped=skipped, job_ids=queued)


@router.post("/ingestion/firecrawl/webhook", response_model=IngestionTriggerResponse)
def ingestion_firecrawl_webhook(
    request: FirecrawlWebhookRequest,
    session: Session = Depends(get_session),
) -> IngestionTriggerResponse:
    scraped = extract_markdown_from_webhook(request.model_dump(exclude_none=True))
    if not scraped.markdown.strip():
        raise HTTPException(status_code=400, detail="Payload sem markdown")

    file_path = save_firecrawl_markdown(
        url=scraped.url,
        markdown=scraped.markdown,
        title=scraped.title,
        description=scraped.description,
    )
    raw, content_hash = load_file_and_hash(file_path)

    result = upsert_document(
        session,
        source_type=SourceType.firecrawl,
        source_uri=url,
        content_path=str(file_path.resolve()),
        content_hash=content_hash,
    )

    if not result.changed:
        session.commit()
        return IngestionTriggerResponse(queued_jobs=0, skipped=1, job_ids=[])

    job = create_ingestion_job(
        session,
        trigger_type=TriggerType.webhook,
        payload={"url": url, "file": str(file_path.resolve()), "size": len(raw)},
        document_id=result.document.id,
    )
    session.commit()

    _enqueue_job(str(job.id))
    return IngestionTriggerResponse(queued_jobs=1, skipped=0, job_ids=[str(job.id)])


@router.post("/ingestion/manual", response_model=IngestionTriggerResponse)
async def ingestion_manual(
    request: ManualIngestionRequest,
    session: Session = Depends(get_session),
) -> IngestionTriggerResponse:
    if bool(request.url) == bool(request.file_path):
        raise HTTPException(status_code=400, detail="Envie somente `url` ou somente `file_path`.")

    if request.file_path:
        file_path = Path(request.file_path).resolve()
        if not file_path.exists() or file_path.suffix.lower() != ".md":
            raise HTTPException(status_code=400, detail="file_path deve apontar para um markdown existente")
        source_type = SourceType.local
        source_uri = None
    else:
        result = await firecrawl_client.scrape_url(request.url or "")
        file_path = save_firecrawl_markdown(
            url=result.url,
            markdown=result.markdown,
            title=result.title,
            description=result.description,
        )
        source_type = SourceType.firecrawl
        source_uri = result.url

    raw, content_hash = load_file_and_hash(file_path)
    upsert = upsert_document(
        session,
        source_type=source_type,
        source_uri=source_uri,
        content_path=str(file_path.resolve()),
        content_hash=content_hash,
    )

    if not upsert.changed:
        session.commit()
        return IngestionTriggerResponse(queued_jobs=0, skipped=1, job_ids=[])

    job = create_ingestion_job(
        session,
        trigger_type=TriggerType.manual,
        payload={"url": request.url, "file": str(file_path.resolve()), "size": len(raw)},
        document_id=upsert.document.id,
    )
    session.commit()

    _enqueue_job(str(job.id))
    return IngestionTriggerResponse(queued_jobs=1, skipped=0, job_ids=[str(job.id)])


@router.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest, session: Session = Depends(get_session)) -> SearchResponse:
    results = await rag_service.semantic_search(
        session,
        query=request.query,
        top_k=request.top_k,
        source_types=request.source_types,
    )
    return SearchResponse(query=request.query, results=results)


@router.post("/skills/{skill_id}/ask", response_model=SkillAskResponse)
async def skill_ask(skill_id: str, request: SkillAskRequest, session: Session = Depends(get_session)) -> SkillAskResponse:
    contexts = await rag_service.semantic_search(session, query=request.query, top_k=request.top_k)
    answer = await rag_service.answer_with_context(skill_id, request.query, contexts)

    citations = [
        {
            "source_uri": item.get("source_uri"),
            "content_path": item.get("content_path"),
            "score": float(item.get("score", 0.0)),
        }
        for item in contexts
    ]
    return SkillAskResponse(skill_id=skill_id, answer=answer, citations=citations)


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(session: Session = Depends(get_session)) -> list[DocumentResponse]:
    rows = session.execute(select(Document).order_by(Document.created_at.desc()).limit(200)).scalars().all()
    return [
        DocumentResponse(
            id=str(row.id),
            source_type=row.source_type.value,
            source_uri=row.source_uri,
            content_path=row.content_path,
            content_hash=row.content_hash,
            status=row.status.value,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.get("/documents/{doc_id}/preview")
def preview_document(
    doc_id: str,
    include_chunks: bool = False,
    session: Session = Depends(get_session),
) -> dict:
    try:
        parsed_id = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Document id inválido") from exc

    doc = session.execute(select(Document).where(Document.id == parsed_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")

    path = Path(doc.content_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Arquivo de origem não está mais em disco")

    raw = path.read_text(encoding="utf-8")
    cleaned = clean_markdown(raw)

    response: dict = {
        "document_id": str(doc.id),
        "source_type": doc.source_type.value,
        "source_uri": doc.source_uri,
        "content_path": doc.content_path,
        "raw_chars": len(raw),
        "cleaned_chars": len(cleaned),
        "cleaned": cleaned,
    }

    if include_chunks:
        chunks = chunk_markdown(
            cleaned,
            max_chars=settings.chunk_size,
            overlap=settings.chunk_overlap,
        )
        chunks = [c for c in chunks if len(c.strip()) >= settings.min_chunk_chars] or chunks
        response["chunks"] = [{"index": i, "length": len(c), "text": c} for i, c in enumerate(chunks)]
        response["chunk_count"] = len(chunks)

    return response


@router.get("/jobs/{job_id}", response_model=IngestionJobResponse)
def get_job(job_id: str, session: Session = Depends(get_session)) -> IngestionJobResponse:
    try:
        parsed_job_id = uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Job id inválido") from exc

    row = session.execute(select(IngestionJob).where(IngestionJob.id == parsed_job_id)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Job não encontrado")

    return IngestionJobResponse(
        id=str(row.id),
        trigger_type=row.trigger_type.value,
        status=row.status.value,
        payload=row.payload,
        document_id=str(row.document_id) if row.document_id else None,
        error=row.error,
        started_at=row.started_at,
        finished_at=row.finished_at,
        created_at=row.created_at,
    )
