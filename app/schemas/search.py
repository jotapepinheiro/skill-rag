from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=30)
    source_types: list[str] | None = None


class SearchResult(BaseModel):
    chunk_id: str
    document_id: str
    content: str
    token_count: int
    metadata: dict
    source_type: str
    source_uri: str | None
    content_path: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
