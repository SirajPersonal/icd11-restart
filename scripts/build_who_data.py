"""Build data/who/*.jsonl.gz from WHO's public ICD-11 MMS 2026-01 SimpleTabulation files.

Usage: python scripts/build_who_data.py [--src DIR]

Downloads (or reads from --src) one zip per language, caches them in build/who/,
and writes deterministic gzip files so rebuilds do not churn git.
Stdlib only. Exits non-zero if validation against data/mms-2026-01.json fails.
"""
import argparse
import gzip
import json
import os
import re
import ssl
import sys
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://icdcdn.who.int/static/releasefiles/2026-01/SimpleTabulation-ICD-11-MMS-{}.zip"
LANGS = ["en", "fr", "es", "pt", "de", "ru", "ar", "zh", "tr", "uz", "cs"]
CACHE = ROOT / "build" / "who"
OUT = ROOT / "data" / "who"
DASHES = re.compile(r"^(?:-\s*)+")


def fetch(lang, src):
    name = f"SimpleTabulation-ICD-11-MMS-{lang}.zip"
    if src:
        return Path(src) / name
    path = CACHE / name
    if not path.exists():
        cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
        ctx = ssl.create_default_context(cafile=cafile or None)
        print(f"downloading {name}", file=sys.stderr)
        with urllib.request.urlopen(URL.format(lang), context=ctx, timeout=120) as r:
            data = r.read()
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    return path


def unquote(cell):
    if len(cell) > 1 and cell[0] == cell[-1] == '"':
        return cell[1:-1].replace('""', '"')
    return cell


def read_rows(zpath, lang):
    """Records end in CRLF, but unquoted coding notes contain LF and sometimes CRLF too,
    so csv cannot parse it; join physical lines until a record has every column."""
    with zipfile.ZipFile(zpath) as z:
        text = z.read(f"SimpleTabulation-ICD-11-MMS-{lang}.txt").decode("utf-8-sig")
    lines = text.split("\r\n")
    header = [unquote(c) for c in lines[0].split("\t")]
    header = header[: header.index("Parent") + 1]  # drop trailing "Version:..." column
    rows, buf = [], None
    for line in lines[1:]:
        buf = line if buf is None else buf + "\n" + line
        n = buf.count("\t") + 1
        if n < len(header):
            continue
        if n > len(header):
            sys.exit(f"{lang}: bad record with {n} cells: {buf[:200]!r}")
        row = dict(zip(header, (unquote(c) for c in buf.split("\t"))))
        buf = None
        row["Title"] = DASHES.sub("", row["Title"]).strip()
        rows.append(row)
    if buf and buf.strip():
        sys.exit(f"{lang}: truncated last record: {buf[:200]!r}")
    return rows


def write_jsonl_gz(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0, compresslevel=9) as gz:
        for rec in records:
            gz.write((json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", help="directory with already-downloaded SimpleTabulation zips")
    args = ap.parse_args()

    mms = json.loads((ROOT / "data" / "mms-2026-01.json").read_text(encoding="utf-8"))
    scoring = {m["code"]: m for m in mms}
    problems = []

    # English: hierarchy, notes. Chapters V (functioning) and X (extension codes) never score; skip them.
    en = [r for r in read_rows(fetch("en", args.src), "en") if r["ChapterNo"] not in ("V", "X")]
    by_found = {}
    for r in en:
        r["id"] = r["Code"] or r["BlockId"] or f"ch{r['ChapterNo']}"
        if r["Foundation URI"]:  # residual (.Y/.Z) rows have none
            by_found[r["Foundation URI"]] = r

    records, unresolved = [], []
    for r in en:
        parent = ""
        if r["ClassKind"] != "chapter":
            p = by_found.get(r["Parent"])
            if p is None:
                unresolved.append(r["id"])
            else:
                parent = p["id"]
        rec = {
            "id": r["id"],
            "code": r["Code"],
            "block": r["BlockId"],
            "kind": r["ClassKind"],
            "title": r["Title"],
            "parent": parent,
            "chapter": r["ChapterNo"],
            "depth": int(r["DepthInKind"]),
            "leaf": r["isLeaf"] == "True",
            "residual": r["IsResidual"] == "True",
            "uri": r["Linearization URI"],
        }
        if r["CodingNote"].strip():
            rec["note"] = r["CodingNote"].strip()
        records.append(rec)

    en_codes = {rec["code"]: rec for rec in records if rec["code"]}
    missing = [c for c in scoring if c not in en_codes]
    mismatch = [(c, m["title"], en_codes[c]["title"]) for c, m in scoring.items()
                if c in en_codes and en_codes[c]["title"] != m["title"]]
    flags = [c for c, m in scoring.items() if c in en_codes and (
        en_codes[c]["leaf"] != m["leaf"] or en_codes[c]["residual"] != m["residual"]
        or en_codes[c]["uri"] != m["uri"] or en_codes[c]["chapter"] != m["chapter"])]
    extra = [c for c in en_codes if c not in scoring]
    print(f"English rows kept: {Counter(r['kind'] for r in records)}")
    print(f"scoring codes: {len(scoring)}; missing from tabulation: {len(missing)} {missing[:5]}")
    print(f"title mismatches: {len(mismatch)} {mismatch[:5]}")
    print(f"leaf/residual/uri/chapter mismatches: {len(flags)} {flags[:5]}")
    print(f"tabulation categories not in scoring list: {len(extra)} {extra[:5]}")
    non_chapter = sum(r["kind"] != "chapter" for r in records)
    print(f"parent resolution: {non_chapter - len(unresolved)}/{non_chapter} non-chapter rows resolved,"
          f" unresolved {unresolved[:5]}")
    notes = sum(1 for c in scoring if "note" in en_codes.get(c, {}))
    print(f"scoring codes with a coding note: {notes}; all rows with a note: {sum('note' in r for r in records)}")
    for cond, msg in [(missing, "missing codes"), (mismatch, "title mismatches"), (flags, "flag mismatches"),
                      (extra, "unexpected codes"), (unresolved, "unresolved parents")]:
        if cond:
            problems.append(msg)

    # Other languages: titles of scoring codes, keyed via the linearization URI (stable across languages).
    uri_to_code = {m["uri"]: c for c, m in scoring.items()}
    i18n = {c: {} for c in scoring}
    for lang in LANGS[1:]:
        same_as_en = 0
        for r in read_rows(fetch(lang, args.src), lang):
            code = uri_to_code.get(r["Linearization URI"])
            if code is None:
                continue
            if r["Code"] != code:
                problems.append(f"{lang}: {r['Linearization URI']} has code {r['Code']}, expected {code}")
                continue
            if r["Title"]:
                i18n[code][lang] = r["Title"]
                same_as_en += r["Title"] == scoring[code]["title"]
        have = sum(lang in t for t in i18n.values())
        print(f"{lang}: titles for {have}/{len(scoring)} scoring codes ({have / len(scoring):.1%}), identical to English: {same_as_en}")
        if have < 0.5 * len(scoring):
            problems.append(f"{lang}: low coverage {have}")

    write_jsonl_gz(OUT / "mms_en.jsonl.gz", records)
    write_jsonl_gz(OUT / "titles_i18n.jsonl.gz",
                   ({"code": c, **t} for c, t in i18n.items() if t))
    for p in sorted(OUT.glob("*.gz")):
        print(f"{p.relative_to(ROOT).as_posix()}: {p.stat().st_size / 1e6:.2f} MB")

    if problems:
        sys.exit("VALIDATION FAILED: " + "; ".join(problems[:20]))
    print("validation OK")


if __name__ == "__main__":
    main()
