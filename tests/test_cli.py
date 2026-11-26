import json

import pytest

from coder.__main__ import code_offline, read_notes, write_atomic


class StubCoder:
    def predict(self, text):
        if "boom" in text:
            raise RuntimeError("bad note")
        return ["BA00.Z"]


def _write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_salvages_ids_from_malformed_lines(tmp_path):
    src = tmp_path / "in.jsonl"
    _write(src, [
        '{"id": "a", "text": "Dx: hypertension"}',
        '{"id": "b", "text": "unterminated',
        '{"id": 7, "text": 12}',
        "not json at all",
        "",
        '{"text": "no id"}',
    ])
    notes = read_notes(src)
    assert notes == [("a", "Dx: hypertension"), ("b", "unterminated"), (7, None)]


def test_salvages_text_and_odd_ids_from_malformed_lines(tmp_path):
    src = tmp_path / "in.jsonl"
    _write(src, [
        r'{"id": "c", "text": "Dx: café 😀 \"x\"\nok", "style": "typed",}',
        r'{"id": "bad\u12", "text": "Imp: asthma"}',
        '{"id": "d", "text": ',
        r'{"id": "e", "text": "lone \ud83d"',
    ])
    assert read_notes(src) == [("c", 'Dx: café \U0001F600 "x"\nok'), (r"bad\u12", "Imp: asthma"),
                               ("d", None), ("e", "lone �")]


def test_every_salvaged_id_gets_a_row(tmp_path):
    notes = [("a", "Dx: hypertension"), ("b", None), ("c", "boom"), ("d", "")]
    rows = code_offline(StubCoder(), notes)
    assert [r["id"] for r in rows] == ["a", "b", "c", "d"]
    assert rows[0]["codes"] == ["BA00.Z"]
    assert all(r["codes"] == [] for r in rows[1:])


def test_write_atomic_replaces_whole_file(tmp_path):
    dst = tmp_path / "sub" / "out.jsonl"
    write_atomic(dst, [{"id": "a", "codes": ["X"]}])
    write_atomic(dst, [{"id": "b", "codes": []}])
    assert [json.loads(x) for x in dst.read_text(encoding="utf-8").splitlines()] == [{"id": "b", "codes": []}]
    assert list(dst.parent.iterdir()) == [dst]


def test_write_atomic_keeps_old_file_on_failure(tmp_path):
    dst = tmp_path / "out.jsonl"
    write_atomic(dst, [{"id": "a", "codes": []}])
    with pytest.raises(TypeError):
        write_atomic(dst, [{"id": object()}])
    assert json.loads(dst.read_text(encoding="utf-8")) == {"id": "a", "codes": []}
    assert list(tmp_path.iterdir()) == [dst]


def test_cli_end_to_end(tmp_path, coder, monkeypatch):
    from coder import __main__ as cli
    from coder import coder as coder_mod

    monkeypatch.setattr(coder_mod.Coder, "load", classmethod(lambda cls: coder))
    src, dst = tmp_path / "in.jsonl", tmp_path / "out.jsonl"
    _write(src, ['{"id": "n1", "text": "Imp: acute otitis media"}', '{"id": "n2", "text": "Imp: acute otitis med',
                 '{"id": "n3"'])
    assert cli.main([str(src), str(dst)]) == 0
    rows = [json.loads(x) for x in dst.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == ["n1", "n2", "n3"]
    assert rows[0]["codes"] and rows[1]["codes"][0] == rows[0]["codes"][0] and rows[2]["codes"] == []
    assert cli.main([str(src)]) == 2
