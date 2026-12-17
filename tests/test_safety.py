"""Commands that must never switch the wrong (or every) light."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def correct(text):
    return client.post("/correct", json={"text": text}).json()


def test_unknown_room_does_not_switch_all_lights():
    assert correct("turn on the garage lights")["status"] != "command"


def test_explicit_all_lights_still_works():
    r = correct("turn on all lights")
    assert r["status"] == "command" and r["entity"] == "light.all"


def test_known_mishearings_still_work():
    assert correct("turn on the bad room")["entity"] == "light.bedroom"
    assert correct("turn off leaving room 1")["entity"] == "light.living_room_1"
