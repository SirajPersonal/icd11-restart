"""Offline ICD-11 coder: retrieval over WHO titles plus a specificity walk."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from . import encoder
from .data import DATA_DIR, Node, load_tree, load_valid_codes
from .focus import focus_segments, negate
from .index import Index
from .lexicon import expand
from .specify import age_words, age_years, walk
from .text import grams, tokens

BODY_W = 0.2  # weight of non-focus note words when a focus was found
NGRAM_W = 0.3  # weight of the char n-gram cosine next to normalised BM25
CLAUSE_DECAY = 0.15  # later clauses of a diagnosis line count a little less
AGE_W = 0.3  # weight of age words (child, adult...) implied by a stated age
EMB_W = 1.0  # weight of the sentence-encoder margin (coder/encoder.py), if loaded
EMB_N = 200  # codes nearest by cosine that get an encoder score

# ICD-11 chapter 18 (pregnancy, childbirth, puerperium) takes precedence for
# conditions in pregnancy, and chapter 19 (perinatal) is for newborns only.
# Without that context those chapters are weak candidates.
_PREGNANT = re.compile(
    r"pregnan|gravid|antenatal|\banc\b|\bg\d+\s*p\d+|\b\d{1,2}\s*/\s*40\b|gestation|postpartum|"
    r"post-partum|puerper|postnatal|embaraz|gestante|grossesse|enceinte|schwanger|gravidez|беремен|"
    r"tehotn|gebelik|hamile|homilador|ujauzito|mjamzito|妊娠|怀孕|孕|حامل|الحمل"
)
_NEWBORN = re.compile(
    r"neonat|newborn|new-born|new born|\b\d{1,2}\s*(?:days?|d)\s*old|\bday \d{1,2} of life|"
    r"nouveau-ne|recien nacido|neugeboren|recem-nascido|новорожд|novorozen|yenidogan|"
    r"chaqaloq|mtoto mchanga|新生儿|حديث الولادة"
)
CONTEXT_W = {  # chapter -> (weight with context, weight without)
    "18": (1.25, 0.5),
    "19": (1.2, 0.4),
}
_CLAUSE = re.compile(r"[,;+\n]|\s(?:and|with|plus|y|et|und|и|ve|va|na|e)\s|\s[-/]\s")
# "?X" is clinical shorthand for a suspected, unconfirmed diagnosis; it runs
# to the end of the sentence. ICD coding reports the confirmed condition.
_SUSPECT = re.compile(r"(?<!\w)\?\s*(?=\w)[^.]*")
SUSPECT_W = 0.5


def _suspected(clause: str, w: float) -> list[tuple[str, float]]:
    """Split a clause into (text, weight) with "?X" parts down-weighted."""
    out, last = [], 0
    for m in _SUSPECT.finditer(clause):
        out.append((clause[last:m.start()], w))
        out.append((m.group(), w * SUSPECT_W))
        last = m.end()
    out.append((clause[last:], w))
    return out


class Coder:
    """Codes free-text clinical notes to ICD-11 MMS codes without network."""

    def __init__(self, nodes: dict[str, Node], valid: set[str]):
        self.nodes = nodes
        self.valid = valid
        self.index = Index(nodes, valid)
        self.enc = encoder.load(self.index.codes)

    @classmethod
    def load(cls, data_dir: Path = DATA_DIR) -> "Coder":
        """Build the coder from data/ (about 20 s, done once)."""
        return cls(load_tree(data_dir), load_valid_codes(data_dir))

    # ------------------------------------------------------------ queries

    def _query(self, text: str):
        """(word weights, char n-gram weights, non-negated folded note)."""
        clean = negate(expand(text))
        segs = focus_segments(clean)
        q: dict[str, float] = {}
        g: dict[str, float] = defaultdict(float)
        for seg, w in segs:
            for i, clause in enumerate(_CLAUSE.split(seg)):
                cw = w * max(0.6, 1 - CLAUSE_DECAY * i)
                for part, pw in _suspected(clause, cw):
                    toks = tokens(part, folded=True)
                    for t in toks:
                        q[t] = max(q.get(t, 0.0), pw)
                    for x in grams(toks):
                        g[x] += pw
        for t in age_words(clean):
            q.setdefault(t, AGE_W)
        body = BODY_W if segs else 1.0
        body_toks = tokens(clean, folded=True)
        for t in body_toks:
            q.setdefault(t, body)
        if not segs:
            for x in grams(body_toks):
                g[x] += 1.0
        return q, g, clean

    def _scores(self, q, g, clean: str) -> dict[int, float]:
        bm = self.index.bm25(q)
        ng = self.index.ngram(g) if g else {}
        top = max(bm.values(), default=0.0) or 1.0
        w = self.index.code_w
        age = age_years(clean)
        has = {
            "18": bool(_PREGNANT.search(clean)),
            "19": bool(_NEWBORN.search(clean)) or (age is not None and age < 0.1),
        }
        cw = {ch: v[0] if has[ch] else v[1] for ch, v in CONTEXT_W.items()}
        chap = self.index.chapter
        em = self._emb(clean)
        out: dict[int, float] = {}
        for c in bm.keys() | ng.keys() | em.keys():
            out[c] = w[c] * cw.get(chap[c], 1.0) * (bm.get(c, 0.0) / top + NGRAM_W * ng.get(c, 0.0)
                                                    + EMB_W * em.get(c, 0.0))
        return out

    def _emb(self, clean: str) -> dict[int, float]:
        """Code index -> cosine above the EMB_N-th nearest, for the EMB_N nearest codes.

        The query is the same non-negated focus text BM25 sees. Subtracting
        the EMB_N-th cosine gives 0 at the cut, so codes just inside it get
        no jump over codes just outside. The margin is kept unscaled: a
        flat, unsure query adds little.
        """
        if self.enc is None:
            return {}
        text = " ; ".join(s for s, _ in focus_segments(clean)) or clean
        top = self.enc.top(text, EMB_N)
        lo = top[-1][1]
        return {c: s - lo for c, s in top}

    # ------------------------------------------------------------ public API

    def is_valid(self, code: str) -> bool:
        """True if code is in data/mms-2026-01.json."""
        return code in self.valid

    def candidates(self, text: str, k: int = 40) -> list[dict]:
        """Top-k categories for a note, best first.

        Each item: {"code", "title", "parent", "block", "score"} where parent
        and block are the English titles of the enclosing category and block.
        """
        q, g, clean = self._query(text)
        sc = self._scores(q, g, clean)
        best = sorted(sc.items(), key=lambda x: -x[1])[:k]
        out = []
        for ci, s in best:
            n = self.nodes[self.index.codes[ci]]
            parent, block = "", ""
            p = self.nodes.get(n.parent) if n.parent else None
            while p is not None:
                if p.kind == "category" and not parent:
                    parent = p.title
                if p.kind == "block":
                    block = p.title
                    break
                p = self.nodes.get(p.parent) if p.parent else None
            out.append({"code": n.code, "title": n.title, "parent": parent, "block": block,
                        "score": round(s, 4)})
        return out

    def specify(self, code: str, text: str) -> str:
        """Most specific valid descendant of code that the note supports."""
        q, _, clean = self._query(text)
        return walk(self.nodes, self.valid, self.index.idf, code, q, clean)

    def resolve(self, code: str, q: dict[str, float], clean: str) -> str:
        """Code to report for a retrieved category.

        A retrieved residual (".Y other specified", ".Z unspecified") matched
        on its parent's words, so the choice among siblings is redone from
        the parent: a documented sibling first, the residual only as fallback.
        """
        n = self.nodes.get(code)
        if n is not None and n.residual and n.parent in self.nodes \
                and self.nodes[n.parent].kind == "category":
            code = self.nodes[n.parent].code
        return walk(self.nodes, self.valid, self.index.idf, code, q, clean)

    def predict(self, text: str) -> list[str]:
        """Up to 3 valid ICD-11 codes, best first."""
        q, g, clean = self._query(text)
        sc = self._scores(q, g, clean)
        ranked = sorted(sc.items(), key=lambda x: -x[1])[:10]
        out: list[str] = []
        for ci, _ in ranked:
            c = self.resolve(self.index.codes[ci], q, clean)
            if c in self.valid and c not in out:
                out.append(c)
            if len(out) == 3:
                break
        return out
