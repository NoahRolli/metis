from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["backend"] == "rules"


def test_correct():
    response = client.post("/correct", json={"text": "turn on the kitchen"})
    assert response.status_code == 200
    assert response.json()["entity"] == "light.kitchen"


def test_empty_text_is_rejected():
    assert client.post("/correct", json={"text": ""}).status_code == 422
