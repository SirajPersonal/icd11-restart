"""Specificity walk: from a retrieved category down to the code to report.

ICD-11 asks for the most specific category the documentation supports.
At each level the walk picks, in order:

1. a non-residual child whose distinguishing words (its title minus the
   parent's and minus words every sibling shares) are documented, with the
   diagnosis focus counting more than the rest of the note;
2. a child that is the "without complication" / "uncomplicated" default;
3. the residual ".Z unspecified" child, or a child titled "Unspecified ..."
   or "... without specification ...";
4. otherwise it stops and keeps the current category.

Blood pressure readings are read as numbers for essential hypertension.
"""
from __future__ import annotations

import re

from .data import Node
from .text import STOPWORDS, WEAK, fold, tokens

MIN_FRACTION = 0.34  # share of a child's distinguishing idf mass that must be documented
_DEFAULT = re.compile(r"\b(?:without(?! specification)|uncomplicated|no complication|not complicated)\b")
_UNSPEC = re.compile(r"^unspecified\b|\bwithout specification\b")
# Any 150/95 or 150 over 95; only consulted when walking essential hypertension.
_BP = re.compile(r"(?<![\d/.])(\d{2,3})\s*(?:/|over|na|sur|zu|на)\s*(\d{2,3})(?![\d/.])")
_AGE = re.compile(
    r"\b(\d{1,3})\s*(?:-?\s*(?:yo|y/o|yrs?|years?)(?:[- ]old)?|y\b|ans?\b|anos?\b|jahre?\b|лет\b|года?\b|let\b|yas\w*|yosh\w*|miaka)"
    r"|\b(?:age[d]?|edad|age|alter|возраст|vek|yas|yosh|umri)\s*:?\s*(\d{1,3})\b"
)
_MONTHS = re.compile(r"\b(\d{1,2})\s*(?:-?\s*(?:mo|mos|months?|mois|meses|monate?|месяц\w*|mesic\w*|ay|oy|miezi))\b")


def age_years(folded: str) -> float | None:
    """Patient age from the note, if stated."""
    m = _MONTHS.search(folded)
    if m:
        return int(m.group(1)) / 12
    m = _AGE.search(folded)
    if m:
        v = int(m.group(1) or m.group(2))
        return v if v < 120 else None
    return None


def age_words(folded: str) -> set[str]:
    """Title words implied by the patient's age (child, adult, infant...)."""
    a = age_years(folded)
    if a is None:
        return set()
    if a < 1:
        return {"infant", "infancy", "child", "childhood", "neonate", "newborn"}
    if a < 10:
        return {"child", "childhood", "children"}
    if a < 18:
        return {"child", "childhood", "children", "adolescent", "adolescence"}
    if a >= 65:
        return {"adult", "adulthood", "elderly", "senile"}
    return {"adult", "adulthood"}


def bp_reading(folded: str) -> tuple[int, int] | None:
    """Highest systolic/diastolic pair written as 'BP 150/95'."""
    best = None
    for m in _BP.finditer(folded):
        s, d = int(m.group(1)), int(m.group(2))
        if 70 <= s <= 300 and 40 <= d <= 160 and s - d >= 15:
            if best is None or s > best[0]:
                best = (s, d)
    return best


def _bp_child(folded: str) -> str | None:
    r = bp_reading(folded)
    if r is None:
        return None
    s, d = r
    if s >= 140 and d >= 90:
        return "BA00.0"
    if d >= 90:
        return "BA00.1"
    if s >= 140:
        return "BA00.2"
    return None


def _shared(kids: list[Node], lang: str) -> set[str]:
    """Words in every sibling's title ("degree" in first/second/third degree)."""
    if len(kids) < 3:
        return set()
    sets = [set(tokens(k.titles.get(lang) or k.title)) for k in kids if not k.residual]
    return set.intersection(*sets) if len(sets) >= 2 else set()


def _documented(parent: Node, child: Node, kids: list[Node], evidence: dict[str, float],
                idf: dict[str, float]) -> float:
    """Documented idf mass of the child's distinguishing words, best language.

    Distinguishing words are in the child's title but neither in the
    parent's nor in every sibling's. Zero unless at least MIN_FRACTION of
    that mass is documented.
    """
    best = 0.0
    for lang, title in child.titles.items():
        ptoks = set(tokens(parent.titles.get(lang) or parent.title)) | _shared(kids, lang)
        dist = {t for t in tokens(title) if t not in ptoks and t not in STOPWORDS and t not in WEAK}
        mass = sum(idf.get(t, 1.0) for t in dist)
        if not mass:
            continue
        got = sum(idf.get(t, 1.0) * evidence.get(t, 0.0) for t in dist)
        if got / mass >= MIN_FRACTION:
            best = max(best, got)
    return best


def walk(nodes: dict[str, Node], valid: set[str], idf: dict[str, float], code: str,
         focus: dict[str, float], folded: str) -> str:
    """Most specific valid descendant of code that the evidence supports.

    focus maps evidence tokens to weights (1.0 for the diagnosis focus,
    lower for the rest of the non-negated note); folded is the whole
    non-negated note, used for numbers and fixed phrases.
    """
    node = nodes.get(code)
    if node is None:
        return code
    evidence = dict(focus)
    for w in age_words(folded):
        evidence[w] = max(evidence.get(w, 0.0), 1.0)
    while True:
        kids = [nodes[c] for c in node.children if c in nodes and nodes[c].kind == "category"
                and nodes[c].code in valid]
        if not kids:
            return node.code
        if node.code == "BA00":
            c = _bp_child(folded)
            if c in valid:
                return c
        best, best_s = None, 0.0
        for k in kids:
            if k.residual:  # "other specified" / "unspecified" are fallbacks, not matches
                continue
            got = _documented(node, k, kids, evidence, idf)
            if got > best_s:
                best, best_s = k, got
        if best is None:
            best = next((k for k in kids if _DEFAULT.search(fold(k.title))), None)
        if best is None:
            best = next((k for k in kids if k.code.endswith("Z")), None)
        if best is None:  # residual without a .Z code, e.g. "Unspecified asthma"
            best = next((k for k in kids if _UNSPEC.search(fold(k.title))), None)
        if best is None:
            return node.code
        node = best
