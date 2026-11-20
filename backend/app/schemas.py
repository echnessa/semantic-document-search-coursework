from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    corpus_id: int
    size_bytes: int
    status: str
    chunk_count: int = 0
    created_at: datetime


class DocumentDetail(DocumentOut):
    content: str


class CorpusIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5)
    corpus_id: int | None = None

    @field_validator("query")
    @classmethod
    def not_blank(cls, value: str):
        if not value.strip():
            raise ValueError("Введите непустой поисковый запрос")
        return value.strip()

    @field_validator("top_k")
    @classmethod
    def valid_k(cls, value: int):
        if value not in (3, 5, 10):
            raise ValueError("Top-K должен быть 3, 5 или 10")
        return value


class SearchResult(BaseModel):
    document_id: int
    title: str
    score: float
    fragment: str
    rank: int


class SearchResponse(BaseModel):
    method: str
    query: str
    results: list[SearchResult]
    elapsed_ms: float


class CompareResponse(BaseModel):
    semantic: SearchResponse
    keyword: SearchResponse


class IndexJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    job_type: str
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    stats: dict = Field(default_factory=dict)
