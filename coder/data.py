"""Load the WHO ICD-11 MMS tabulation shipped under data/.

Only codes listed in data/mms-2026-01.json may ever be output.
The tabulation in data/who/ adds the hierarchy (chapters, blocks, categories),
English coding notes and titles in ten more languages.
"""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LANGS = ("en", "ar", "cs", "de", "es", "fr", "pt", "ru", "tr", "uz", "zh")


@dataclass
class Node:
    """One row of the tabulation: a chapter, block or category."""

    id: str
    kind: str  # "chapter" | "block" | "category"
    code: str
    title: str
    parent: str | None
    chapter: str
    leaf: bool
    residual: bool
    note: str = ""
    titles: dict = field(default_factory=dict)  # lang -> title, "en" included
    children: list = field(default_factory=list)  # child ids in release order


def _jsonl_gz(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def load_valid_codes(data_dir: Path = DATA_DIR) -> set[str]:
    """The set of codes the grader accepts (data/mms-2026-01.json)."""
    with open(data_dir / "mms-2026-01.json", encoding="utf-8") as f:
        return {row["code"] for row in json.load(f)}


def load_tree(data_dir: Path = DATA_DIR) -> dict[str, Node]:
    """Return id -> Node for every chapter, block and category, children linked."""
    nodes: dict[str, Node] = {}
    for r in _jsonl_gz(data_dir / "who" / "mms_en.jsonl.gz"):
        nodes[r["id"]] = Node(
            id=r["id"], kind=r["kind"], code=r.get("code") or "", title=r["title"],
            parent=r.get("parent"), chapter=r.get("chapter") or "",
            leaf=bool(r.get("leaf")), residual=bool(r.get("residual")),
            note=r.get("note") or "", titles={"en": r["title"]},
        )
    for r in _jsonl_gz(data_dir / "who" / "titles_i18n.jsonl.gz"):
        n = nodes.get(r["code"])
        if n is None:
            continue
        for lang in LANGS[1:]:
            t = r.get(lang)
            if t:
                n.titles[lang] = t
    for n in nodes.values():
        p = nodes.get(n.parent) if n.parent else None
        if p is not None:
            p.children.append(n.id)
    return nodes
