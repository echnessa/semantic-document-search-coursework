"""Семантический и ключевой поиск по одному и тому же актуальному индексу."""
import time

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Document, DocumentChunk
from app.schemas import SearchRequest, SearchResponse
from app.services.embeddings import embed
from app.services.ranking import aggregate_hits


def _filters(request: SearchRequest):
    filters = [Document.status == 'indexed', DocumentChunk.model_version == get_settings().embedding_model]
    if request.corpus_id is not None:
        filters.append(Document.corpus_id == request.corpus_id)
    return filters


def _response(method: str, request: SearchRequest, hits, started: float) -> SearchResponse:
    return SearchResponse(
        method=method, query=request.query,
        results=aggregate_hits(hits, request.top_k),
        elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
    )


def semantic_search(db: Session, request: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    filters = _filters(request)
    # При отсутствии актуального индекса не загружаем тяжёлую ML-модель.
    indexed = select(DocumentChunk.id).join(Document).where(*filters).limit(1)
    if db.scalar(indexed) is None:
        return _response('semantic', request, [], started)

    vector = embed([request.query])[0]
    distance = DocumentChunk.embedding.cosine_distance(vector)
    query = (select(Document.id, Document.name, DocumentChunk.content, (1 - distance).label('score'))
             .join(DocumentChunk, Document.id == DocumentChunk.document_id)
             .where(*filters).order_by(distance).limit(5000))
    return _response('semantic', request, db.execute(query).all(), started)


def keyword_search(db: Session, request: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    tsv = func.to_tsvector(literal_column("'russian'::regconfig"), DocumentChunk.content)
    tsq = func.plainto_tsquery(literal_column("'russian'::regconfig"), request.query)
    rank = func.ts_rank_cd(tsv, tsq)
    query = (select(Document.id, Document.name, DocumentChunk.content, rank.label('score'))
             .join(DocumentChunk, Document.id == DocumentChunk.document_id)
             .where(*_filters(request), tsv.op('@@')(tsq))
             .order_by(rank.desc()).limit(5000))
    return _response('keyword', request, db.execute(query).all(), started)
