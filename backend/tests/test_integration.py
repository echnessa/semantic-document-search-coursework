"""Интеграционные тесты требуют PostgreSQL + pgvector; запуск: RUN_INTEGRATION=1 pytest."""
import os
import pytest
from sqlalchemy import select, text
from app.db import SessionLocal
from app.models import Document, DocumentChunk

pytestmark = pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="Не задан RUN_INTEGRATION=1")


def test_pgvector_extension_and_tables():
    with SessionLocal() as db:
        assert db.scalar(text("SELECT extname FROM pg_extension WHERE extname='vector'")) == "vector"
        assert db.scalar(text("SELECT COUNT(*) FROM corpora")) >= 1


def test_document_chunk_foreign_key():
    with SessionLocal() as db:
        constraints = db.execute(text("SELECT count(*) FROM pg_constraint WHERE conname='document_chunks_document_id_fkey'" )).scalar_one()
        assert constraints == 1


def test_reindex_replaces_chunks_and_delete_cascades(monkeypatch):
    """Тест реальных транзакций с детерминированными векторами без ML-весов."""
    import hashlib
    from app.models import Corpus
    from app.services.indexing import enqueue_job, claim_job, run_job
    import app.services.indexing as indexing
    from app.config import get_settings
    from uuid import uuid4
    fake_text = "Проверка целостности индексирования. " * 18 + uuid4().hex
    checksum = hashlib.sha256(fake_text.encode()).hexdigest()
    monkeypatch.setattr(indexing, "embed", lambda fragments: [[0.1] * get_settings().embedding_dimensions for _ in fragments])
    monkeypatch.setattr(indexing, "fit_model_context", lambda fragments: fragments)
    with SessionLocal.begin() as db:
        document = Document(corpus_id=1, name="integration.txt", content=fake_text, checksum=checksum,
                            size_bytes=len(fake_text.encode()), status="pending")
        db.add(document)
        db.flush()
        doc_id = document.id
    try:
        with SessionLocal() as db:
            job = enqueue_job(db, "build")
        with SessionLocal() as db:
            claimed = claim_job(db)
            assert claimed.id == job.id
        run_job(job.id)
        with SessionLocal() as db:
            before = db.scalar(select(__import__('sqlalchemy').func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc_id))
            assert before > 0
            assert db.get(Document, doc_id).status == "indexed"
        with SessionLocal() as db:
            job2 = enqueue_job(db, "rebuild")
        with SessionLocal() as db:
            claimed = claim_job(db)
            assert claimed.id == job2.id
        run_job(job2.id)
        with SessionLocal() as db:
            after = db.scalar(select(__import__('sqlalchemy').func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc_id))
            assert after == before
    finally:
        with SessionLocal.begin() as db:
            doc = db.get(Document, doc_id)
            if doc:
                db.delete(doc)
    with SessionLocal() as db:
        assert db.scalar(select(__import__('sqlalchemy').func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc_id)) == 0
