from pathlib import Path

import pytest

from coder import encoder


def test_missing_encoder_falls_back_with_one_warning(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CODER_ENC_DIR", str(tmp_path))
    assert encoder.load(["BA00"]) is None
    err = capsys.readouterr().err
    assert err.count("encoder off") == 1


class StubEncoder:
    def __init__(self, ci):
        self.ci = ci

    def top(self, text, n):
        return [(self.ci, 0.9)] + [(i, 0.5) for i in range(n - 1) if i != self.ci]


def test_encoder_score_brings_in_non_lexical_match(coder, monkeypatch):
    note = "Assessment: zzqx vrrp"  # no word or n-gram matches any title
    ci = coder.index.codes.index("BA41.Z")
    monkeypatch.setattr(coder, "enc", None)
    assert "BA41.Z" not in coder.predict(note)
    monkeypatch.setattr(coder, "enc", StubEncoder(ci))
    monkeypatch.setattr("coder.coder.EMB_W", 5.0)  # outweigh stray n-gram hits
    assert coder.predict(note)[0].startswith("BA41")


def test_no_encoder_scores_match_lexical_only(coder, monkeypatch):
    monkeypatch.setattr(coder, "enc", None)
    assert coder._emb("asthma") == {}


def test_real_model_meaning_match():
    pytest.importorskip("onnxruntime")
    pytest.importorskip("tokenizers")
    d = encoder.enc_dir()
    if not (Path(d) / encoder.MODEL).exists():
        pytest.skip("no encoder model built")
    e = encoder.Encoder(d)
    q, mi, asthma = e.embed(["query: heart attack", "passage: Acute myocardial infarction",
                             "passage: Asthma"])
    assert q @ mi > q @ asthma
