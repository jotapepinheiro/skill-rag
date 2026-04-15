from pydantic import BaseModel, Field


class FirecrawlWebhookRequest(BaseModel):
    url: str | None = None
    markdown: str | None = None
    data: dict | list | None = None


class ManualIngestionRequest(BaseModel):
    url: str | None = None
    file_path: str | None = None


class IngestionTriggerResponse(BaseModel):
    queued_jobs: int = Field(default=0)
    skipped: int = Field(default=0)
    job_ids: list[str] = Field(default_factory=list)
