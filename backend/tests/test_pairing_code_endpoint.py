from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_pairing_code_endpoint_returns_current_render_code(monkeypatch):
    monkeypatch.setattr(settings, "DEVICE_PAIRING_CODE", "render-code-for-phone-pairing")

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/device/pairing-code")

    assert response.status_code == 200
    assert response.json() == {"pairing_code": "render-code-for-phone-pairing"}


def test_pairing_code_endpoint_reports_missing_configuration(monkeypatch):
    monkeypatch.setattr(settings, "DEVICE_PAIRING_CODE", "")

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/device/pairing-code")

    assert response.status_code == 503
    assert response.json()["detail"] == "Pairing code is not configured in Render"
