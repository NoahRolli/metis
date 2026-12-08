from app.corrector.rules import RuleCorrector

corrector = RuleCorrector()


def test_clear_command():
    result = corrector.correct("turn on the kitchen")
    assert result.status == "command"
    assert result.action == "turn_on"
    assert result.entity == "light.kitchen"


def test_accent_error_is_corrected():
    result = corrector.correct("turn off the bad room")
    assert result.status == "command"
    assert result.entity == "light.bedroom"


def test_brightness():
    result = corrector.correct("set the kitchen to 40 percent")
    assert result.action == "set_brightness"
    assert result.value == 40


def test_no_action_is_no_command():
    result = corrector.correct("what a nice evening")
    assert result.status == "no_command"
    assert result.action is None


def test_empty_input():
    assert corrector.correct("   ").status == "no_command"
