import time
from sqlalchemy import select, func, literal_column
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Document, DocumentChunk
from app.schemas import SearchRequest, SearchResponse
from app.services.ranking import aggregate_hits
from app.services.embeddings import embed


def semantic_search(db: Session, request: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    model_version = get_settings().embedding_model
    predicate = [Document.status == "indexed", DocumentChunk.model_version == model_version]
    if request.corpus_id is not None:
        predicate.append(Document.corpus_id == request.corpus_id)
    if not db.scalar(select(func.count(DocumentChunk.id)).join(
            Document, Document.id == DocumentChunk.document_id).where(*predicate)):
        return SearchResponse(method="semantic", query=request.query, results=[], elapsed_ms=0)
    vector = embed([request.query])[0]
    distance = DocumentChunk.embedding.cosine_distance(vector)
    query = (select(Document.id, Document.name, DocumentChunk.content, (1 - distance).label("score"))
             .join(DocumentChunk, Document.id == DocumentChunk.document_id)
             .where(*predicate).order_by(distance).limit(5000))
    return SearchResponse(method="semantic", query=request.query,
                          results=aggregate_hits(db.execute(query).all(), request.top_k),
                          elapsed_ms=round((time.perf_counter() - started) * 1000, 2))


def keyword_search(db: Session, request: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    tsv = func.to_tsvector(literal_column("'russian'::regconfig"), DocumentChunk.content)
    tsq = func.plainto_tsquery(literal_column("'russian'::regconfig"), request.query)
    rank = func.ts_rank_cd(tsv, tsq)
    predicate = [Document.status == "indexed", tsv.op("@@")(tsq)]
    if request.corpus_id is not None:
        predicate.append(Document.corpus_id == request.corpus_id)
    query = (select(Document.id, Document.name, DocumentChunk.content, rank.label("score"))
             .join(DocumentChunk, Document.id == DocumentChunk.document_id)
             .where(*predicate).order_by(rank.desc()).limit(5000))
    return SearchResponse(method="keyword", query=request.query,
                          results=aggregate_hits(db.execute(query).all(), request.top_k),
                          elapsed_ms=round((time.perf_counter() - started) * 1000, 2))
