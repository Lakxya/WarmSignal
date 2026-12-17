"""Tests for health endpoint and Swagger/OpenAPI availability."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_swagger_docs_and_openapi_available(client: TestClient) -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    openapi_res = client.get("/openapi.json")
    assert openapi_res.status_code == 200
    spec = openapi_res.json()
    assert "/health" in spec["paths"]
    assert "/requests" in spec["paths"]
    assert "/requests/{requestId}/allocation" in spec["paths"]
    assert "/deliveries/{deliveryId}/deliver" in spec["paths"]
