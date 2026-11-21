"""Реальная PostgreSQL/pgvector без загрузки модели Sentence Transformers."""
import hashlib
import os
import time
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.models import Document, DocumentChunk, IndexJob
from app.services import indexing
from app.config import get_settings

pytestmark = pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="Нужна тестовая PostgreSQL + pgvector")


def _create_document(name, body, corpus_id):
    with SessionLocal.begin() as db:
        doc = Document(corpus_id=corpus_id, name=name, content=body,
                       checksum=hashlib.sha256(body.encode()).hexdigest(),
                       size_bytes=len(body.encode()), status="pending")
        db.add(doc)
        db.flush()
        return doc.id


def _clean_documents(ids):
    with SessionLocal.begin() as db:
        for doc_id in ids:
            doc = db.get(Document, doc_id)
            if doc:
                db.delete(doc)


def _fake_model(monkeypatch):
    monkeypatch.setattr(indexing, "get_model", lambda: object())
    monkeypatch.setattr(indexing, "fit_model_context", lambda parts: parts)
    monkeypatch.setattr(indexing, "embed", lambda parts: [[1.0] + [0.0] * 383 for _ in parts])


def test_database_schema_and_vector_extension():
    with SessionLocal() as db:
        assert db.scalar(text("SELECT extname FROM pg_extension WHERE extname='vector'")) == "vector"
        assert db.scalar(text("SELECT to_regclass('public.corpora') IS NOT NULL"))
        assert db.scalar(text("SELECT count(*) FROM pg_constraint WHERE conname='document_chunks_document_id_fkey'")) == 1


def test_two_documents_finish_and_reindex_without_duplicates(monkeypatch, corpus_id):
    _fake_model(monkeypatch)
    marker = uuid4().hex
    ids = [_create_document("first.txt", "Текст первого документа. " * 25 + marker, corpus_id),
           _create_document("second.txt", "Текст второго документа. " * 25 + marker, corpus_id)]
    try:
        with SessionLocal() as db:
            job = indexing.enqueue_job(db, "build")
        with SessionLocal() as db:
            assert indexing.claim_job(db).id == job.id
        indexing.run_job(job.id)
        with SessionLocal() as db:
            done = db.get(IndexJob, job.id)
            assert done.status == "completed"
            assert done.stats["stage"] == "completed"
            assert done.stats["documents"] == 2
            assert done.stats["total_documents"] == 2
            assert done.stats["chunks"] >= 2
            assert done.completed_at is not None
            counts = {i: db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == i)) for i in ids}
            assert all(count > 0 for count in counts.values())
        with SessionLocal() as db:
            repeated = indexing.enqueue_job(db, "rebuild")
        with SessionLocal() as db:
            indexing.claim_job(db)
        indexing.run_job(repeated.id)
        with SessionLocal() as db:
            assert db.get(IndexJob, repeated.id).status == "completed"
            for doc_id in ids:
                assert db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc_id)) == counts[doc_id]
    finally:
        _clean_documents(ids)
    with SessionLocal() as db:
        assert db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id.in_(ids))) == 0


def test_model_failure_becomes_failed_job(monkeypatch, corpus_id):
    _fake_model(monkeypatch)
    monkeypatch.setattr(indexing, "get_model", lambda: (_ for _ in ()).throw(RuntimeError("Модель недоступна")))
    ids = [_create_document("broken.txt", "Ошибка модели " + uuid4().hex, corpus_id)]
    try:
        with SessionLocal() as db:
            job = indexing.enqueue_job(db, "build")
        with SessionLocal() as db:
            indexing.claim_job(db)
        indexing.run_job(job.id)
        with SessionLocal() as db:
            failed = db.get(IndexJob, job.id)
            assert failed.status == "failed"
            assert failed.completed_at is not None
            assert failed.stats["stage"] == "failed"
            assert "Модель недоступна" in failed.error_message
    finally:
        _clean_documents(ids)


def test_crashed_worker_retries_at_most_once():
    with SessionLocal() as db:
        job = indexing.enqueue_job(db, "build")
    with SessionLocal() as db:
        assert indexing.claim_job(db).stats["attempts"] == 1
    with SessionLocal() as db:
        indexing.recover_interrupted_jobs(db)
    with SessionLocal() as db:
        assert db.get(IndexJob, job.id).status == "queued"
    with SessionLocal() as db:
        assert indexing.claim_job(db).stats["attempts"] == 2
    with SessionLocal() as db:
        indexing.recover_interrupted_jobs(db)
    with SessionLocal() as db:
        failed = db.get(IndexJob, job.id)
        assert failed.status == "failed"
        assert failed.stats["stage"] == "failed"
        assert "повторно" in failed.error_message


def test_index_step_timeout_marks_job_failed(monkeypatch, corpus_id):
    _fake_model(monkeypatch)
    real_settings = get_settings()
    monkeypatch.setattr(indexing, "get_settings", lambda: real_settings.model_copy(update={"index_step_timeout_seconds": 0.05}))
    monkeypatch.setattr(indexing, "get_model", lambda: time.sleep(0.4))
    ids = [_create_document("timeout.txt", "Сбой ожидания модели " + uuid4().hex, corpus_id)]
    try:
        with SessionLocal() as db:
            job = indexing.enqueue_job(db, "build")
        with SessionLocal() as db:
            indexing.claim_job(db)
        with pytest.raises(indexing.IndexStepTimeout):
            indexing.run_job(job.id)
        with SessionLocal() as db:
            failed = db.get(IndexJob, job.id)
            assert failed.status == "failed"
            assert failed.completed_at is not None
            assert "время ожидания" in failed.error_message
    finally:
        _clean_documents(ids)


def test_replace_while_embedding_does_not_store_stale_chunks(monkeypatch, corpus_id):
    _fake_model(monkeypatch)
    ids = [_create_document("concurrent.txt", "Старая версия текста " + uuid4().hex, corpus_id)]
    doc_id = ids[0]

    def replace_while_embedding(parts):
        new_content = "Новая версия текста " + uuid4().hex
        with SessionLocal.begin() as db:
            doc = db.get(Document, doc_id)
            doc.content = new_content
            doc.checksum = hashlib.sha256(new_content.encode()).hexdigest()
            doc.status = "pending"
        return [[1.0] + [0.0] * 383 for _ in parts]

    monkeypatch.setattr(indexing, "embed", replace_while_embedding)
    try:
        with SessionLocal() as db:
            job = indexing.enqueue_job(db, "build")
        with SessionLocal() as db:
            indexing.claim_job(db)
        indexing.run_job(job.id)
        with SessionLocal() as db:
            assert db.get(IndexJob, job.id).status == "completed"
            assert db.get(Document, doc_id).status == "pending"
            assert db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == doc_id)) == 0
    finally:
        _clean_documents(ids)
