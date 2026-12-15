from app.corrector.matching import score, similarity


def test_split_compound_matches_by_sound():
    assert similarity("bad room", "bedroom") >= 0.9


def test_similar_sounding_word_matches():
    assert score("leaving room 1", "living room 1") >= 0.9


def test_wrong_index_still_penalised():
    assert score("kitchen 2", "kitchen 1") < score("kitchen 1", "kitchen 1")


def test_short_codes_fall_back_to_spelling():
    assert similarity("bed", "bad") < 0.9


def test_filler_words_are_ignored():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).post("/correct", json={"text": "Um, turn off kitchen 2"}).json()
    assert r["status"] == "command"
    assert r["targets"] == ["light.kitchen_2"]
