"""Документы, корпуса и безопасность удаления на настоящей PostgreSQL."""
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from app.main import app
from app.db import SessionLocal
from app.models import Corpus, Document, DocumentChunk

pytestmark = pytest.mark.skipif(os.getenv('RUN_INTEGRATION') != '1', reason='Нужна тестовая БД')


def test_no_default_corpus_and_upload_requires_selection():
    with TestClient(app) as client:
        names = [c['name'] for c in client.get('/api/corpora').json()]
        assert 'Основной корпус' not in names
        response = client.post('/api/documents/upload', files=[('files', ('test.txt', b'hello', 'text/plain'))])
        assert response.status_code == 422


def test_upload_duplicate_replace_and_delete(corpus_id):
    marker = uuid4().hex
    text1 = ('Первый вариант документа ' + marker).encode()
    text2 = ('Изменённое содержание документа ' + marker).encode()
    with TestClient(app) as client:
        uploaded = client.post(f'/api/documents/upload?corpus_id={corpus_id}', files=[('files', ('test.txt', text1, 'text/plain'))])
        assert uploaded.status_code == 201
        doc_id = uploaded.json()['created'][0]['id']
        try:
            duplicate = client.post(f'/api/documents/upload?corpus_id={corpus_id}', files=[('files', ('test-again.txt', text1, 'text/plain'))])
            assert duplicate.status_code == 201
            assert duplicate.json()['created'] == []
            assert duplicate.json()['duplicates'][0]['document_id'] == doc_id
            changed = client.put(f'/api/documents/{doc_id}', files={'file': ('new.txt', text2, 'text/plain')})
            assert changed.status_code == 200
            assert changed.json()['status'] == 'pending'
            assert changed.json()['chunk_count'] == 0
            fetched = client.get(f'/api/documents/{doc_id}')
            assert fetched.json()['content'].encode() == text2
            assert fetched.json()['name'] == 'new.txt'
        finally:
            assert client.delete(f'/api/documents/{doc_id}').status_code == 204


def test_reject_invalid_txt_without_saving(corpus_id):
    with TestClient(app) as client:
        for name, content, expected in [
            ('wrong.pdf', b'test', 415),
            ('wrong.txt', b'\xff\xf0\xfe', 422),
            ('empty.txt', b'  \n', 422),
            ('nul.txt', b'text\x00inside', 422),
        ]:
            response = client.post(f'/api/documents/upload?corpus_id={corpus_id}', files=[('files', (name, content, 'text/plain'))])
            assert response.status_code == expected


def test_delete_empty_corpus(corpus_id):
    with TestClient(app) as client:
        assert client.delete(f'/api/corpora/{corpus_id}').status_code == 204
        assert client.delete(f'/api/corpora/{corpus_id}').status_code == 404
        assert all(c['id'] != corpus_id for c in client.get('/api/corpora').json())


def test_delete_corpus_removes_documents_and_vectors_but_not_others(corpus_id):
    unique = uuid4().hex
    with SessionLocal.begin() as db:
        doc = Document(corpus_id=corpus_id, name='record.txt', content=unique,
                       checksum=unique * 2, size_bytes=len(unique), status='indexed')
        db.add(doc)
        db.flush()
        doc_id = doc.id
        db.add(DocumentChunk(document_id=doc_id, position=0, content='Архивные документы',
                             embedding=[1.] + [0.] * 383, model_version='test'))
    with TestClient(app) as client:
        assert client.delete(f'/api/corpora/{corpus_id}').status_code == 204
        assert client.get(f'/api/documents/{doc_id}').status_code == 404
        assert client.get('/api/health').status_code == 200
    with SessionLocal() as db:
        assert db.get(Corpus, corpus_id) is None
        assert db.scalar(select(func.count()).select_from(Document).where(Document.corpus_id == corpus_id)) == 0
        assert db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == doc_id)) == 0
