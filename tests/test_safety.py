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


def test_overheard_talk_never_switches():
    # Fragment of a conversation that happens to start like a command
    r = correct("turn on the bed one and then we talk about the lamp later")
    assert r["status"] != "command"


def test_alexandria_number_is_one_bulb():
    r = correct("turn off alexandria 2")
    assert r["status"] == "command" and r["targets"] == ["light.alexandria_bulb_2"]


def test_plant_lamp_is_not_a_bookshelf_bulb():
    r = correct("turn off plant living room")
    assert r["status"] == "command" and r["entity"] == "switch.plant_livingroom"
