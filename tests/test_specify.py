from coder.specify import age_words, age_years, bp_reading
from coder.text import fold


def test_age_parsing():
    assert age_years(fold("45M, 45 year old man")) == 45
    assert age_years(fold("18mo girl")) == 1.5
    assert age_years(fold("no age here")) is None
    assert "adult" in age_words(fold("45 yo"))
    assert "child" in age_words(fold("8 years old"))


def test_bp_reading_takes_highest_plausible_pair():
    assert bp_reading(fold("BP 150/95, repeat 160 over 100")) == (160, 100)
    assert bp_reading(fold("date 12/10, dose 1/2")) is None


def test_bp_picks_hypertension_subtype(coder):
    assert coder.specify("BA00", "Imp: hypertension. BP 160/100") == "BA00.0"
    assert coder.specify("BA00", "Imp: hypertension. BP 150/85") == "BA00.2"


def test_walk_takes_documented_child(coder):
    assert coder.specify("1E90", "Dx: chickenpox, uncomplicated") == "1E90.0"


def test_walk_uses_age(coder):
    assert coder.specify("5B81.0", "8 year old boy. Dx: obesity") == "5B81.00"
    assert coder.specify("5B81.0", "45 year old man. Dx: obesity") == "5B81.01"


def test_walk_falls_back_to_unspecified(coder):
    # no child documented: the residual .Z child is the code to report
    assert coder.specify("1F40", "Imp: falciparum malaria") == "1F40.Z"
    # "without specification of infectious agent" acts as the unspecified child
    assert coder.specify("1A40", "Dx: gastroenteritis") == "1A40.Z"


def test_resolve_redoes_residual_choice_from_parent(coder):
    q, _, clean = coder._query("Dx: chickenpox, uncomplicated")
    assert coder.resolve("1E90.Z", q, clean) == "1E90.0"


def test_specify_returns_valid_code(coder):
    for code in ("BA00", "1E90", "CA23", "5A11"):
        assert coder.is_valid(coder.specify(code, "Dx: unspecified condition"))
