from pydantic import BaseModel, Field


class SkillAskRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=20)


class SkillAskCitation(BaseModel):
    source_uri: str | None
    content_path: str
    score: float


class SkillAskResponse(BaseModel):
    skill_id: str
    answer: str
    citations: list[SkillAskCitation]
