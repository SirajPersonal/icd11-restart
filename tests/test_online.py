"""The prompt builder and the online step of the CLI, against the local mock."""
import json
import time

import pytest

from coder import __main__ as cli
from coder import llm as L
from coder import prompt as P
from tests.mock_api import MockAPI, note_of

NOTES = [
    ("n1", "Imp: acute appendicitis, no peritonitis on CT. Lap appendicectomy."),
    ("n2", "Dx: essential hypertension, start amlodipine."),
    ("n3", None),
    ("n4", "Femme 45 ans, cystite aiguë à E. coli. Fosfomycine."),
]


def test_tree_groups_candidates_under_their_parent(coder):
    codes = [c["code"] for c in coder.candidates("acute appendicitis without peritonitis", 40)]
    tree, shown = P.candidate_tree(coder, codes, None)
    lines = tree.splitlines()
    head = next(i for i, x in enumerate(lines) if x.startswith("[1] "))
    assert "DB10.0 Acute appendicitis (has subcodes)" in lines[head]
    assert any(x.strip().startswith("DB10.02 ") for x in lines[head + 1:head + 4])
    assert any(x.strip().startswith("DB10.Z ") for x in lines)  # the residual sibling is shown
    assert len(shown) == len(set(shown)) and all(coder.is_valid(c) for c in shown)
    assert all(c in tree for c in shown)


def test_tree_size_cap_and_kids_cap(coder):
    codes = [c["code"] for c in coder.candidates("fracture of forearm", 40)]
    _, shown = P.candidate_tree(coder, codes, None, cap=10)
    _, full = P.candidate_tree(coder, codes, None)
    # The cap is checked before each group, so one group may run past it.
    assert 10 <= len(shown) <= 10 + P.MAX_KIDS + 1 < len(full) + P.MAX_KIDS + 1
    big = max((n for n in coder.nodes.values() if n.kind == "category"), key=lambda n: len(n.children))
    tree, _ = P.candidate_tree(coder, [big.code], None)
    assert "more children not shown" in tree
    assert len([x for x in tree.splitlines() if x.startswith("    ") and "note:" not in x]) == P.MAX_KIDS + 1


def test_tree_shows_titles_in_the_note_language(coder):
    text = "Femme 45 ans, cystite aiguë à E. coli. Fosfomycine."
    codes = [c["code"] for c in coder.candidates(text, 40)]
    lang = P.note_language(coder.nodes, text, codes)
    assert lang == "fr"
    tree, _ = P.candidate_tree(coder, codes, lang)
    assert " | " in tree and "ystite" in tree
    assert P.note_language(coder.nodes, "患者高血压病史十年，规律服用氨氯地平。", []) == "zh"
    assert P.note_language(coder.nodes, "Dx: essential hypertension", ["BA00"]) is None


def test_user_message_and_round_two():
    m = P.user_message("x" * (P.NOTE_CHARS + 50), "TREE")
    assert m.count("<<<") == 1 and "[...]" in m and m.index("<<<") < m.index("TREE")
    m2 = P.user_message("note", "TREE", previous={"primary_english": "y", "codes": ["A"], "search": "z"})
    assert "second and last round" in m2 and "codes: A" in m2


def test_finalize_keeps_only_listed_valid_codes(coder):
    offline = ["BA00.Z", "BA01"]
    shown = {"DB10.02", "DB10.0", "BA00.Z"}
    text = "acute appendicitis with generalised peritonitis"
    assert P.finalize(coder, text, ["NOPE", "1A00"], shown, offline) == offline  # unlisted or invalid
    assert P.finalize(coder, text, "DB10.02", shown, offline) == offline  # not a list
    out = P.finalize(coder, text, [" DB10.02 ", "DB10.02", "BA00.Z"], shown, offline)
    assert out == ["DB10.02", "BA00.Z", "BA01"]
    spec = P.finalize(coder, text, ["DB10.0"], shown, offline)[0]
    assert spec.startswith("DB10.0") and coder.is_valid(spec)


def _run(tmp_path, monkeypatch, coder, notes, env):
    monkeypatch.setattr(L, "_pause", lambda s: None)
    src, dst = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    src.write_text("".join(json.dumps({"id": i, "text": t}) + "\n" for i, t in notes), encoding="utf-8")
    rows = cli.code_offline(coder, cli.read_notes(src))
    offline = [dict(r) for r in rows]
    t = time.monotonic()
    cli.code_online(coder, cli.read_notes(src), rows, dst, time.monotonic(), env=env)
    took = time.monotonic() - t
    got = [json.loads(x) for x in dst.read_text(encoding="utf-8").splitlines()] if dst.exists() else None
    return offline, got, took


def test_dead_proxy_means_offline_fast(tmp_path, monkeypatch, coder):
    env = {"OPENAI_API_KEY": "sk-fake", "ANTHROPIC_API_KEY": "sk-ant-fake", "HTTPS_PROXY": "http://127.0.0.1:9"}
    offline, got, took = _run(tmp_path, monkeypatch, coder, NOTES, env)
    assert got is None and took < 15  # the offline file written by main stays as it is


def test_mock_run_codes_every_note(tmp_path, monkeypatch, coder):
    api = MockAPI(answer=lambda body: coder.predict(note_of(body))[:1] + ["NOT-A-CODE"])
    try:
        env = {"OPENAI_API_KEY": "sk-fake", "CODER_OPENAI_URL": api.openai_url}
        offline, got, _ = _run(tmp_path, monkeypatch, coder, NOTES, env)
    finally:
        api.close()
    assert [r["id"] for r in got] == [i for i, _ in NOTES]
    assert all(coder.is_valid(c) for r in got for c in r["codes"])
    assert got[2]["codes"] == []  # no text, no call
    assert len(api.requests) == 3
    assert [r["codes"][0] for r in got if r["codes"]] == [r["codes"][0] for r in offline if r["codes"]]
    body = api.requests[0][2]
    assert body["model"] in L.PRICES and body["messages"][0]["content"] == P.SYSTEM


def test_invalid_answers_keep_the_offline_codes(tmp_path, monkeypatch, coder):
    api = MockAPI(answer=lambda body: ["XX99.9", "BA00"])  # BA00 is valid but not listed for most notes
    try:
        env = {"ANTHROPIC_API_KEY": "sk-fake", "CODER_ANTHROPIC_URL": api.anthropic_url}
        offline, got, _ = _run(tmp_path, monkeypatch, coder, NOTES[:1], env)
    finally:
        api.close()
    assert got == offline and api.requests[0][0] == "/anthropic"


def test_deadline_zero_makes_no_calls(tmp_path, monkeypatch, coder):
    api = MockAPI()
    try:
        env = {"OPENAI_API_KEY": "sk-fake", "CODER_OPENAI_URL": api.openai_url, "CODER_DEADLINE_S": "0"}
        offline, got, _ = _run(tmp_path, monkeypatch, coder, NOTES, env)
    finally:
        api.close()
    assert api.requests == [] and got == offline


def test_server_errors_keep_the_offline_codes(tmp_path, monkeypatch, coder):
    api = MockAPI()
    api.steps += [{"status": 500, "body": {}}] * 100
    try:
        env = {"OPENAI_API_KEY": "sk-fake", "CODER_OPENAI_URL": api.openai_url}
        offline, got, _ = _run(tmp_path, monkeypatch, coder, NOTES, env)
    finally:
        api.close()
    assert got == offline


@pytest.mark.parametrize("override", ["gpt-6-luna", "claude-haiku-5-5"])
def test_model_override(tmp_path, monkeypatch, coder, override):
    api = MockAPI()
    try:
        env = {"OPENAI_API_KEY": "k", "ANTHROPIC_API_KEY": "k", "CODER_MODEL": override,
               "CODER_OPENAI_URL": api.openai_url, "CODER_ANTHROPIC_URL": api.anthropic_url}
        _run(tmp_path, monkeypatch, coder, NOTES[:1], env)
    finally:
        api.close()
    assert {b["model"] for _, _, b in api.requests} == {override}
