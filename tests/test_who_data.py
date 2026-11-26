import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    with gzip.open(ROOT / "data" / "who" / name, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


MMS = json.loads((ROOT / "data" / "mms-2026-01.json").read_text(encoding="utf-8"))
EN = load("mms_en.jsonl.gz")
I18N = {r["code"]: r for r in load("titles_i18n.jsonl.gz")}


def test_english_covers_every_scoring_code_with_same_title():
    by_code = {r["code"]: r for r in EN if r["code"]}
    assert {m["code"]: m["title"] for m in MMS} == {c: r["title"] for c, r in by_code.items()}


def test_every_parent_resolves():
    ids = {r["id"] for r in EN}
    assert all(r["parent"] in ids for r in EN if r["kind"] != "chapter")
    assert {r["chapter"] for r in EN if r["kind"] == "chapter"} == {f"{i:02d}" for i in range(1, 27)}


def test_translations():
    assert I18N["1A00"]["fr"] == "Choléra"
    assert set(I18N) <= {m["code"] for m in MMS}
    assert sum("zh" in r for r in I18N.values()) > 17000
