from coder.focus import clinician_turns, focus_segments, negate
from coder.lexicon import expand
from coder.text import fold, norm_word, tokens


def test_fold_strips_case_accents_and_compatibility_forms():
    assert fold("Anémie Ⅳ") == "anemie iv"


def test_tokens_normalise_british_spelling_and_plurals():
    assert tokens("Haemorrhages of the oesophagus") == ["hemorrhage", "of", "the", "esophagus"]
    assert norm_word("tumour") == "tumor"
    assert norm_word("virus") == "virus"


def test_tokens_split_cjk_into_bigrams():
    assert tokens("糖尿病") == ["糖尿", "尿病"]


def test_expand_keeps_term_and_adds_icd_wording():
    assert expand("Known HTN, URTI today") == (
        "known htn (essential hypertension), urti (acute upper respiratory infection) today"
    )


def test_negate_blanks_negated_spans_and_keeps_length():
    s = fold("Fever and cough. No vomiting, denies chest pain.")
    out = negate(s)
    assert len(out) == len(s)
    assert "fever" in out and "cough" in out
    assert "vomiting" not in out and "chest pain" not in out


def test_negate_handles_post_cues():
    out = negate(fold("Malaria ruled out. Cough present."))
    assert "malaria" not in out and "cough present" in out


def test_focus_takes_impression_header_and_stops_at_plan():
    segs = focus_segments(negate(expand("45M c/o cough x3d. Imp: Acute bronchitis. Plan: rest")))
    assert segs == [("acute bronchitis.", 1.0)]


def test_focus_reads_spoken_cue_in_clinician_turn():
    note = "Doctor: Hello.\nPatient: I have a cough.\nDoctor: This is acute bronchitis."
    folded = negate(expand(note))
    assert clinician_turns(folded) == ["hello.", "this is acute bronchitis."]
    assert focus_segments(folded) == [("acute bronchitis", 0.9)]


def test_no_focus_for_plain_prose():
    assert focus_segments(negate(fold("cough for three days"))) == []
