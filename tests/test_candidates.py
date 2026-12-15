from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_clarification_candidates_carry_targets_and_name():
    r = client.post("/correct", json={"text": "turn on kitchen 3"}).json()
    assert r["status"] == "clarify"
    assert r["candidates"]
    for c in r["candidates"]:
        assert c["targets"], c
        assert c["name"], c


def test_command_carries_spoken_name():
    r = client.post("/correct", json={"text": "turn on the bad room"}).json()
    assert r["status"] == "command"
    assert r["name"] == "bedroom"
