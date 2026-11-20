"""Проверяем API загрузки и обновления на настоящей базе (без ML)."""
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.skipif(os.getenv("RUN_INTEGRATION") != "1", reason="Нужна тестовая PostgreSQL + pgvector")


def test_upload_duplicate_replace_and_delete():
    marker = uuid4().hex
    text1 = ("Первый вариант документа " + marker).encode()
    text2 = ("Изменённое содержание документа " + marker).encode()
    with TestClient(app) as client:
        uploaded = client.post("/api/documents/upload?corpus_id=1", files=[("files", ("test.txt", text1, "text/plain"))])
        assert uploaded.status_code == 201
        doc_id = uploaded.json()["created"][0]["id"]
        try:
            duplicate = client.post("/api/documents/upload?corpus_id=1", files=[("files", ("test-again.txt", text1, "text/plain"))])
            assert duplicate.status_code == 201
            assert duplicate.json()["created"] == []
            assert duplicate.json()["duplicates"][0]["document_id"] == doc_id
            changed = client.put(f"/api/documents/{doc_id}", files={"file": ("new.txt", text2, "text/plain")})
            assert changed.status_code == 200
            assert changed.json()["status"] == "pending"
            assert changed.json()["chunk_count"] == 0
            fetched = client.get(f"/api/documents/{doc_id}")
            assert fetched.json()["content"].encode() == text2
            assert fetched.json()["name"] == "new.txt"
        finally:
            assert client.delete(f"/api/documents/{doc_id}").status_code == 204


def test_reject_invalid_txt_without_saving():
    with TestClient(app) as client:
        for name, content, expected in [
            ("wrong.pdf", b"test", 415),
            ("wrong.txt", b"\xff\xf0\xfe", 422),
            ("empty.txt", b"  \n", 422),
            ("nul.txt", b"text\x00inside", 422),
        ]:
            response = client.post("/api/documents/upload", files=[("files", (name, content, "text/plain"))])
            assert response.status_code == expected
