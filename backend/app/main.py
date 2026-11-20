"""REST API интеллектуального поиска. Интерфейс отделён от ML-ядра."""
import hashlib
from pathlib import Path
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import FastAPI, Depends, File, UploadFile, HTTPException, Query
from fastapi.responses import JSONResponse
from app.config import get_settings
from app.db import session_dependency
from app.models import Corpus, Document, DocumentChunk, IndexJob
from app.schemas import (CorpusIn, DocumentOut, DocumentDetail, SearchRequest,
                         SearchResponse, CompareResponse, IndexJobOut)
from app.services.indexing import enqueue_job
from app.services.search import semantic_search, keyword_search

app = FastAPI(title="Семантический поиск документов", version="1.0.0", description="Поиск по русскоязычным TXT-документам", docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")


def document_out(db: Session, doc: Document) -> dict:
    count = db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc.id)) or 0
    return {"id": doc.id, "name": doc.name, "corpus_id": doc.corpus_id, "size_bytes": doc.size_bytes,
            "status": doc.status, "chunk_count": count, "created_at": doc.created_at}


@app.get("/api/health")
def health(db: Session = Depends(session_dependency)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception:
        raise HTTPException(503, "База данных недоступна")


@app.get("/api/corpora")
def list_corpora(db: Session = Depends(session_dependency)):
    return [{"id": x.id, "name": x.name} for x in db.scalars(select(Corpus).order_by(Corpus.id))]


@app.post("/api/corpora", status_code=201)
def create_corpus(payload: CorpusIn, db: Session = Depends(session_dependency)):
    corpus = Corpus(name=payload.name.strip())
    db.add(corpus)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Корпус с таким названием уже существует")
    return {"id": corpus.id, "name": corpus.name}


@app.post("/api/documents/upload", status_code=201)
async def upload(files: list[UploadFile] = File(...), corpus_id: int = 1,
                 db: Session = Depends(session_dependency)):
    if not db.get(Corpus, corpus_id):
        raise HTTPException(404, "Корпус не найден")
    if not files:
        raise HTTPException(422, "Выберите хотя бы один TXT-файл")
    created, duplicates = [], []
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    for uploaded in files:
        name = Path(uploaded.filename or "").name
        if not name.lower().endswith(".txt") or len(name) > 255:
            raise HTTPException(415, f"Требуется TXT-файл: {name}")
        raw = await uploaded.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise HTTPException(413, f"Файл слишком большой: {name}")
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(422, f"Файл не в UTF-8: {name}")
        if not content.strip() or "\x00" in content:
            raise HTTPException(422, f"Пустое или некорректное содержимое: {name}")
        checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
        existing = db.scalar(select(Document.id).where(Document.corpus_id == corpus_id, Document.checksum == checksum))
        if existing:
            duplicates.append({"name": name, "document_id": existing})
            continue
        document = Document(name=name, content=content, checksum=checksum, status="pending",
                            corpus_id=corpus_id, size_bytes=len(raw))
        db.add(document)
        try:
            db.commit()
            db.refresh(document)
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(Document.id).where(Document.corpus_id == corpus_id, Document.checksum == checksum))
            duplicates.append({"name": name, "document_id": existing})
            continue
        created.append(document_out(db, document))
    return {"created": created, "duplicates": duplicates}


@app.get("/api/documents", response_model=list[DocumentOut])
def documents(corpus_id: int | None = None, db: Session = Depends(session_dependency)):
    query = select(Document).order_by(Document.id.desc())
    if corpus_id is not None:
        query = query.where(Document.corpus_id == corpus_id)
    return [document_out(db, doc) for doc in db.scalars(query)]


@app.get("/api/documents/{document_id}", response_model=DocumentDetail)
def document_detail(document_id: int, db: Session = Depends(session_dependency)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(404, "Документ не найден")
    return {**document_out(db, doc), "content": doc.content}


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int, db: Session = Depends(session_dependency)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(404, "Документ не найден")
    db.delete(doc)
    db.commit()


def start_job(kind: str, db: Session):
    try:
        return enqueue_job(db, kind)
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.post("/api/index/build", response_model=IndexJobOut, status_code=202)
def build_index(db: Session = Depends(session_dependency)):
    return start_job("build", db)


@app.post("/api/index/rebuild", response_model=IndexJobOut, status_code=202)
def rebuild_index(db: Session = Depends(session_dependency)):
    return start_job("rebuild", db)


@app.get("/api/index/jobs/{job_id}", response_model=IndexJobOut)
def get_job(job_id: int, db: Session = Depends(session_dependency)):
    job = db.get(IndexJob, job_id)
    if not job:
        raise HTTPException(404, "Задание не найдено")
    return job


@app.get("/api/index/status")
def index_status(db: Session = Depends(session_dependency)):
    settings = get_settings()
    latest = db.scalar(select(IndexJob).order_by(IndexJob.id.desc()).limit(1))
    return {
        "documents": db.scalar(select(func.count(Document.id))) or 0,
        "indexed_documents": db.scalar(select(func.count(Document.id)).where(Document.status == "indexed")) or 0,
        "chunks": db.scalar(select(func.count(DocumentChunk.id))) or 0,
        "model": settings.embedding_model,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "latest_job": IndexJobOut.model_validate(latest).model_dump(mode="json") if latest else None,
    }


@app.post("/api/search/semantic", response_model=SearchResponse)
def search_semantic(payload: SearchRequest, db: Session = Depends(session_dependency)):
    try:
        return semantic_search(db, payload)
    except Exception as exc:
        raise HTTPException(503, f"Семантический поиск недоступен: {exc}")


@app.post("/api/search/keyword", response_model=SearchResponse)
def search_keyword(payload: SearchRequest, db: Session = Depends(session_dependency)):
    return keyword_search(db, payload)


@app.post("/api/search/compare", response_model=CompareResponse)
def search_compare(payload: SearchRequest, db: Session = Depends(session_dependency)):
    try:
        return CompareResponse(semantic=semantic_search(db, payload), keyword=keyword_search(db, payload))
    except Exception as exc:
        raise HTTPException(503, f"Сравнение недоступно: {exc}")
