import time
from sqlalchemy import select, delete, text
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import SessionLocal
from app.models import Document, DocumentChunk, IndexJob, utc_now
from app.services.text import split_chunks
from app.services.embeddings import embed, fit_model_context


def enqueue_job(db: Session, kind: str) -> IndexJob:
    # Отклоняем конкурентную полную индексацию; workers используют SKIP LOCKED.
    db.execute(text("SELECT pg_advisory_xact_lock(15862026)"))
    exists = db.scalar(select(IndexJob.id).where(IndexJob.status.in_(["queued", "running"])).limit(1))
    if exists is not None:
        raise ValueError("Индексация уже выполняется")
    job = IndexJob(status="queued", job_type=kind, stats={})
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def claim_job(db: Session) -> IndexJob | None:
    with db.begin():
        job = db.scalar(select(IndexJob).where(IndexJob.status == "queued")
                        .order_by(IndexJob.id).with_for_update(skip_locked=True).limit(1))
        if job:
            job.status = "running"
            job.started_at = utc_now()
    return job


def run_job(job_id: int) -> None:
    settings = get_settings()
    started = time.perf_counter()
    stats = {"documents": 0, "chunks": 0, "duration_seconds": 0}
    with SessionLocal() as db:
        job = db.get(IndexJob, job_id)
        if job is None:
            return
        doc_query = select(Document.id)
        if job.job_type == "build":
            doc_query = doc_query.where(Document.status != "indexed")
        doc_ids = list(db.scalars(doc_query.order_by(Document.id)).all())
    try:
        for doc_id in doc_ids:
            with SessionLocal() as db:
                document = db.get(Document, doc_id)
                if document is None:
                    continue
                content = document.content
            fragments = fit_model_context(split_chunks(content, settings.chunk_size, settings.chunk_overlap))
            if not fragments:
                raise ValueError(f"Документ {doc_id} не содержит текста")
            vectors = embed(fragments)
            with SessionLocal.begin() as db:
                document = db.get(Document, doc_id, with_for_update=True)
                if document is None:
                    continue
                db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
                for position, (fragment, vector) in enumerate(zip(fragments, vectors, strict=True)):
                    db.add(DocumentChunk(document_id=doc_id, position=position, content=fragment,
                                         embedding=vector, model_version=settings.embedding_model))
                document.status = "indexed"
            stats["documents"] += 1
            stats["chunks"] += len(fragments)
            stats["duration_seconds"] = round(time.perf_counter() - started, 3)
            with SessionLocal.begin() as db:
                job = db.get(IndexJob, job_id)
                job.stats = dict(stats)
        with SessionLocal.begin() as db:
            job = db.get(IndexJob, job_id)
            job.status = "completed"
            job.completed_at = utc_now()
            job.stats = {**stats, "duration_seconds": round(time.perf_counter() - started, 3)}
    except Exception as exc:
        with SessionLocal.begin() as db:
            job = db.get(IndexJob, job_id)
            job.status = "failed"
            job.completed_at = utc_now()
            job.error_message = str(exc)[:2000]
            job.stats = {**stats, "duration_seconds": round(time.perf_counter() - started, 3)}
