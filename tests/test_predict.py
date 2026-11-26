def test_is_valid(coder):
    assert coder.is_valid("BA00.0")
    assert not coder.is_valid("XX99")


def test_candidates_shape(coder):
    cands = coder.candidates("Dx: malaria", k=5)
    assert len(cands) == 5
    assert set(cands[0]) == {"code", "title", "parent", "block", "score"}
    assert cands[0]["block"] == "Malaria"
    assert [c["score"] for c in cands] == sorted((c["score"] for c in cands), reverse=True)


def test_predict_smoke(coder):
    cases = {
        "Imp: Uncomplicated falciparum malaria": "1F40",
        "Dx: community acquired pneumonia": "CA40",
        "Imp: Acute otitis media, right ear": "AB00",
        "Diagnostic: paludisme simple": "1F4",
    }
    for text, prefix in cases.items():
        codes = coder.predict(text)
        assert 1 <= len(codes) <= 3
        assert all(coder.is_valid(c) for c in codes)
        assert len(set(codes)) == len(codes)
        assert codes[0].startswith(prefix), (text, codes)


def test_negated_condition_is_not_predicted(coder):
    codes = coder.predict("Dx: acute bronchitis. No malaria, RDT negative.")
    assert not any(c.startswith("1F4") for c in codes)


def test_suspected_diagnosis_ranks_below_confirmed(coder):
    codes = coder.predict("Dx: anaemia in pregnancy ?malaria")
    assert codes[0].startswith("JB64")


def test_empty_and_odd_input(coder):
    assert all(coder.is_valid(c) for c in coder.predict(""))
    assert all(coder.is_valid(c) for c in coder.predict("???  ..."))
