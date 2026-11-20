"""API проверки без запуска БД и загрузки ML-модели."""
from fastapi.testclient import TestClient
from app.main import app


def test_openapi_routes():
    paths = app.openapi()["paths"]
    for path in ["/api/documents/upload", "/api/documents", "/api/documents/{document_id}",
                 "/api/index/build", "/api/index/rebuild", "/api/index/status",
                 "/api/search/semantic", "/api/search/keyword", "/api/search/compare", "/api/health"]:
        assert path in paths


def test_search_validation_without_db():
    from app.db import session_dependency
    app.dependency_overrides[session_dependency] = lambda: None
    try:
        with TestClient(app) as client:
            response = client.post("/api/search/semantic", json={"query": " ", "top_k": 5})
            assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
