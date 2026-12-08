from app.corrector.matching import normalize, score, split_index


def test_normalize_drops_filler_and_maps_numbers():
    assert normalize("Turn on the Library two, please!") == "turn on library 2"


def test_normalize_joins_bulb_suffix():
    assert normalize("library one b") == "library 1b"


def test_split_index():
    assert split_index("bedroom 2") == ("bedroom", "2")
    assert split_index("library 1b") == ("library", "1b")
    assert split_index("kitchen") == ("kitchen", None)


def test_split_words_still_match():
    # Whisper hears "bedroom" as "bad room".
    assert score("bad room", "bedroom") > 0.8


def test_wrong_index_is_penalised():
    assert score("bedroom 1", "bedroom 2") < score("bedroom 1", "bedroom 1")
