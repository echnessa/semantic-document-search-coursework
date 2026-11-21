"""Регрессия: старые векторы не участвуют в поиске после смены модели."""
import hashlib
import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.main import document_out
from app.models import Corpus, Document, DocumentChunk
from app.schemas import SearchRequest
from app.services import search

pytestmark = pytest.mark.skipif(os.getenv('RUN_INTEGRATION') != '1', reason='Нужна PostgreSQL + pgvector')


def test_search_ignores_chunks_from_previous_embedding_model(monkeypatch):
    phrase = 'передача технической документации'
    model = get_settings().embedding_model
    vector = [1.0] + [0.0] * 383
    monkeypatch.setattr(search, 'embed', lambda _: [vector])

    with SessionLocal.begin() as db:
        corpus = Corpus(name=f'Проверка версии {uuid4().hex}')
        db.add(corpus)
        db.flush()
        doc = Document(corpus_id=corpus.id, name='old.txt', content=phrase,
                       checksum=hashlib.sha256(phrase.encode()).hexdigest(),
                       size_bytes=len(phrase.encode()), status='indexed')
        db.add(doc)
        db.flush()
        doc_id, corpus_id = doc.id, corpus.id
        db.add(DocumentChunk(document_id=doc_id, position=0, content=phrase,
                             embedding=vector, model_version='previous-model'))

    try:
        request = SearchRequest(query=phrase, corpus_id=corpus_id, top_k=3)
        with SessionLocal() as db:
            assert document_out(db, db.get(Document, doc_id))["status"] == "pending"
            assert search.semantic_search(db, request).results == []
            assert search.keyword_search(db, request).results == []
        with SessionLocal.begin() as db:
            chunk = db.scalar(select(DocumentChunk).where(DocumentChunk.document_id == doc_id))
            chunk.model_version = model
        with SessionLocal() as db:
            assert document_out(db, db.get(Document, doc_id))["status"] == "indexed"
            assert search.semantic_search(db, request).results[0].document_id == doc_id
            assert search.keyword_search(db, request).results[0].document_id == doc_id
    finally:
        with SessionLocal.begin() as db:
            doc = db.get(Document, doc_id)
            if doc:
                db.delete(doc)
        with SessionLocal.begin() as db:
            corpus = db.get(Corpus, corpus_id)
            if corpus:
                db.delete(corpus)
