from fastapi.testclient import TestClient

from app.main import app


def test_vite_origin_is_allowed_for_api_preflight():
    client = TestClient(app)
    response = client.options(
        "/experience/requests",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_untrusted_web_origin_is_not_allowed():
    client = TestClient(app)
    response = client.options(
        "/experience/requests",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
