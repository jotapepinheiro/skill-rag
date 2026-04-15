from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class DocumentResponse(BaseModel):
    id: str
    source_type: str
    source_uri: str | None
    content_path: str
    content_hash: str
    status: str
    created_at: datetime
    updated_at: datetime


class IngestionJobResponse(BaseModel):
    id: str
    trigger_type: str
    status: str
    payload: dict
    document_id: str | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
