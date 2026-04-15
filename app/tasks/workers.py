from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from celery.utils.log import get_task_logger
from sqlalchemy import delete, select

from app.db.models import Document, DocumentChunk, IngestionJob, ProcessingStatus
from app.db.session import SessionLocal
from app.core.config import settings
from app.services.chunking import chunk_markdown, estimate_tokens
from app.services.embeddings import EmbeddingService
from app.services.ingestion import mark_job_completed, mark_job_failed, mark_job_processing
from app.services.markdown_clean import clean_markdown
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(name="app.tasks.workers.process_ingestion_job")
def process_ingestion_job(job_id: str) -> None:
    embeddings = EmbeddingService()

    with SessionLocal() as session:
        try:
            parsed_job_id = uuid.UUID(job_id)
        except ValueError:
            logger.error("Job id inválido: %s", job_id)
            return

        job = session.execute(select(IngestionJob).where(IngestionJob.id == parsed_job_id)).scalar_one_or_none()
        if not job:
            logger.error("Job %s não encontrado", job_id)
            return

        document = session.execute(select(Document).where(Document.id == job.document_id)).scalar_one_or_none()
        if not document:
            mark_job_failed(session, job, "Documento não encontrado para o job")
            session.commit()
            return

        try:
            mark_job_processing(session, job)
            document.status = ProcessingStatus.processing
            session.commit()

            content_path = Path(document.content_path)
            if not content_path.exists():
                raise FileNotFoundError(f"Arquivo não encontrado: {content_path}")

            markdown = clean_markdown(content_path.read_text(encoding="utf-8"))
            chunks = chunk_markdown(
                markdown,
                max_chars=settings.chunk_size,
                overlap=settings.chunk_overlap,
            )
            filtered_chunks = [c for c in chunks if len(c.strip()) >= settings.min_chunk_chars]
            if filtered_chunks:
                chunks = filtered_chunks
            vectors = asyncio.run(embeddings.embed_texts(chunks))
            if vectors and len(vectors[0]) != settings.embedding_dimensions:
                raise ValueError(
                    "embedding dimension mismatch: "
                    f"expected {settings.embedding_dimensions}, got {len(vectors[0])}"
                )

            session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))

            for idx, (chunk_text, vector) in enumerate(zip(chunks, vectors, strict=True)):
                session.add(
                    DocumentChunk(
                        document_id=document.id,
                        chunk_index=idx,
                        chunk_text=chunk_text,
                        embedding=vector,
                        token_count=estimate_tokens(chunk_text),
                        metadata_json={
                            "source_type": document.source_type.value,
                            "source_uri": document.source_uri,
                            "content_path": document.content_path,
                        },
                    )
                )

            document.status = ProcessingStatus.completed
            mark_job_completed(session, job)
            session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Falha ao processar job %s", job_id)
            session.rollback()
            job = session.execute(select(IngestionJob).where(IngestionJob.id == parsed_job_id)).scalar_one_or_none()
            document = (
                session.execute(select(Document).where(Document.id == job.document_id)).scalar_one_or_none()
                if job
                else None
            )
            if not job:
                logger.error("Job %s não encontrado após rollback", job_id)
                return
            if document:
                document.status = ProcessingStatus.failed
            mark_job_failed(session, job, str(exc))
            session.commit()
