from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, IngestionJob, ProcessingStatus, SourceType, TriggerType
from app.services.storage import compute_sha256


@dataclass
class UpsertResult:
    document: Document
    changed: bool


def load_file_and_hash(path: Path) -> tuple[bytes, str]:
    raw = path.read_bytes()
    return raw, compute_sha256(raw)


def upsert_document(
    session: Session,
    *,
    source_type: SourceType,
    source_uri: str | None,
    content_path: str,
    content_hash: str,
) -> UpsertResult:
    by_path = session.execute(select(Document).where(Document.content_path == content_path)).scalar_one_or_none()

    if by_path:
        if by_path.content_hash == content_hash:
            return UpsertResult(document=by_path, changed=False)
        by_path.content_hash = content_hash
        by_path.status = ProcessingStatus.pending
        by_path.source_uri = source_uri
        return UpsertResult(document=by_path, changed=True)

    existing_hash = session.execute(
        select(Document).where(Document.content_hash == content_hash)
    ).scalar_one_or_none()
    if existing_hash:
        return UpsertResult(document=existing_hash, changed=False)

    doc = Document(
        source_type=source_type,
        source_uri=source_uri,
        content_path=content_path,
        content_hash=content_hash,
        status=ProcessingStatus.pending,
    )
    session.add(doc)
    session.flush()
    return UpsertResult(document=doc, changed=True)


def create_ingestion_job(
    session: Session,
    *,
    trigger_type: TriggerType,
    payload: dict,
    document_id,
) -> IngestionJob:
    job = IngestionJob(
        trigger_type=trigger_type,
        status=ProcessingStatus.pending,
        payload=payload,
        document_id=document_id,
    )
    session.add(job)
    session.flush()
    return job


def mark_job_processing(session: Session, job: IngestionJob) -> None:
    job.status = ProcessingStatus.processing
    job.started_at = datetime.now(UTC)


def mark_job_completed(session: Session, job: IngestionJob) -> None:
    job.status = ProcessingStatus.completed
    job.finished_at = datetime.now(UTC)


def mark_job_failed(session: Session, job: IngestionJob, error: str) -> None:
    job.status = ProcessingStatus.failed
    job.error = error
    job.finished_at = datetime.now(UTC)
