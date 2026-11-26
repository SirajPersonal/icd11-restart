"""Retrieval index over ICD-11 titles in all 11 WHO languages.

Two scorers, both built once at start-up from data/who/:

* BM25 over word tokens. Every (code, language) title is one document.
  The code's own title counts in full; titles of its parent categories
  (0.3) and of its block (0.15) are weaker context, so "Unspecified asthma"
  is still found by "asthma" and a chapter's vocabulary still helps.
  Document length is the own title only. A coverage factor rewards titles
  whose own content words are mostly present in the query, so "Gastritis"
  prefers "Gastritis, unspecified" over "Alcoholic gastritis".
* TF-IDF cosine on character 4-grams of the own titles, which tolerates
  inflection (Russian, Czech, Turkish), compounds (German) and misspellings.

A code's score is the best of its language documents.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from .data import LANGS, Node
from .text import STOPWORDS, WEAK, fold, grams, tokens

K1, B = 1.2, 0.75
PARENT_W, BLOCK_W = 0.3, 0.15
COVER_FLOOR = 0.3  # score multiplier when no own content word matches
NGRAM_MAX_DF = 0.02  # drop char n-grams found in more than 2% of documents

# Chapters that rarely carry a note's main condition.
CHAPTER_W = {"25": 0.5, "26": 0.5, "23": 0.7}
RESIDUAL_OTHER_W = 0.85  # ".Y other specified" categories
NEG_TITLE_W = 0.5  # "X without Y" titles when the note documents Y

# "without ..." inside a title, up to the next comma: those words describe
# what the category excludes, so they are not evidence for it.
_TITLE_NEG = re.compile(
    r"(?:(?<!\w)(?:without|sin|sans|ohne|bez|без|sem|بدون|دون)(?!\w)|未提及|不伴)([^,，;]*)"
)


def split_title(title: str) -> tuple[str, str]:
    """(positive part, excluded part) of a folded title."""
    f = fold(title)
    neg = [m.group(1) for m in _TITLE_NEG.finditer(f)]
    return _TITLE_NEG.sub(" ", f), " ".join(neg)


def _ancestors(nodes: dict[str, Node], n: Node) -> tuple[list[Node], Node | None]:
    cats, block = [], None
    p = nodes.get(n.parent) if n.parent else None
    while p is not None:
        if p.kind == "category":
            cats.append(p)
        elif p.kind == "block" and block is None:
            block = p
        p = nodes.get(p.parent) if p.parent else None
    return cats, block


class Index:
    """Postings for BM25 and char n-gram cosine over category titles."""

    def __init__(self, nodes: dict[str, Node], valid: set[str]):
        self.codes: list[str] = []
        doc_code: list[int] = []
        own_lists: list[list[str]] = []
        ctx_lists: list[dict[str, float]] = []
        self.code_w: list[float] = []
        self.chapter: list[str] = []
        neg_lists: list[set[str]] = []
        cache: dict[str, list[str]] = {}

        def toks_of(s: str) -> list[str]:
            r = cache.get(s)
            if r is None:
                r = cache[s] = tokens(s)
            return r

        for n in nodes.values():
            if n.kind != "category" or n.code not in valid:
                continue
            ci = len(self.codes)
            self.codes.append(n.code)
            w = CHAPTER_W.get(n.chapter, 1.0)
            if n.residual and n.code.endswith("Y"):
                w *= RESIDUAL_OTHER_W
            self.code_w.append(w)
            self.chapter.append(n.chapter)
            cats, block = _ancestors(nodes, n)
            for lang in LANGS:
                t = n.titles.get(lang)
                if not t:
                    continue
                ctx: dict[str, float] = {}
                for p in cats:
                    for tok in toks_of(p.titles.get(lang) or p.title):
                        ctx[tok] = max(ctx.get(tok, 0.0), PARENT_W)
                if block is not None:
                    for tok in toks_of(block.titles.get(lang) or block.title):
                        ctx[tok] = max(ctx.get(tok, 0.0), BLOCK_W)
                pos, neg = split_title(t)
                doc_code.append(ci)
                own = tokens(pos, folded=True)
                own_lists.append(own)
                neg_lists.append(set(tokens(neg, folded=True)) - STOPWORDS - set(own) if neg else set())
                ctx_lists.append(ctx)
        self.doc_code = doc_code
        nd = len(doc_code)
        self.n_docs = nd

        # document frequency over own+context words
        df: dict[str, int] = defaultdict(int)
        for own, ctx in zip(own_lists, ctx_lists):
            for tok in set(own) | ctx.keys():
                df[tok] += 1
        self.idf = {t: math.log(1 + (nd - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        avgdl = sum(len(o) for o in own_lists) / max(nd, 1)

        # postings: tok -> list of (doc, bm25 contribution, own idf mass)
        post: dict[str, list] = defaultdict(list)
        self.mass = [0.0] * nd
        for d, (own, ctx) in enumerate(zip(own_lists, ctx_lists)):
            tf: dict[str, float] = defaultdict(float)
            for tok in own:
                tf[tok] += 1.0
            content = {t for t in tf if t not in STOPWORDS and t not in WEAK}
            self.mass[d] = sum(self.idf[t] for t in content) or 1.0
            for tok, c in ctx.items():
                if tok not in tf:
                    tf[tok] = c
            norm = K1 * (1 - B + B * len(own) / avgdl)
            for tok, f in tf.items():
                if tok in STOPWORDS:
                    continue
                idf = self.idf[tok]
                post[tok].append((d, idf * f * (K1 + 1) / (f + norm), idf if tok in content else 0.0))
        self.post = dict(post)
        npost: dict[str, list[int]] = defaultdict(list)
        for d, neg in enumerate(neg_lists):
            for tok in neg:
                npost[tok].append(d)
        self.npost = dict(npost)

        # char 4-gram tf-idf, unit-normalised per document
        gdf: dict[str, int] = defaultdict(int)
        doc_grams = []
        for own in own_lists:
            g: dict[str, int] = defaultdict(int)
            for x in grams(own):
                g[x] += 1
            doc_grams.append(g)
            for x in g:
                gdf[x] += 1
        cap = NGRAM_MAX_DF * nd
        self.gidf = {x: math.log(nd / f) for x, f in gdf.items() if f <= cap}
        gpost: dict[str, list] = defaultdict(list)
        for d, g in enumerate(doc_grams):
            vec = {x: (1 + math.log(c)) * self.gidf[x] for x, c in g.items() if x in self.gidf}
            nrm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            for x, v in vec.items():
                gpost[x].append((d, v / nrm))
        self.gpost = dict(gpost)

    # ------------------------------------------------------------ scoring

    def bm25(self, q: dict[str, float]) -> dict[int, float]:
        """Code index -> best BM25 x coverage over its language documents."""
        score: dict[int, float] = defaultdict(float)
        cov: dict[int, float] = defaultdict(float)
        for tok, w in q.items():
            for d, c, m in self.post.get(tok, ()):
                score[d] += w * c
                if m:
                    cov[d] += m * min(w, 1.0)
        excluded = {d for tok, w in q.items() if w >= 0.5 for d in self.npost.get(tok, ())}
        best: dict[int, float] = {}
        mass, dc = self.mass, self.doc_code
        for d, s in score.items():
            frac = min(cov.get(d, 0.0) / mass[d], 1.0)
            s *= COVER_FLOOR + (1 - COVER_FLOOR) * frac
            if d in excluded:
                s *= NEG_TITLE_W
            ci = dc[d]
            if s > best.get(ci, 0.0):
                best[ci] = s
        return best

    def ngram(self, q: dict[str, float]) -> dict[int, float]:
        """Code index -> best char 4-gram cosine over its language documents."""
        qv = {x: w * self.gidf[x] for x, w in q.items() if x in self.gidf}
        nrm = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        score: dict[int, float] = defaultdict(float)
        for x, v in qv.items():
            v /= nrm
            for d, dv in self.gpost[x]:
                score[d] += v * dv
        best: dict[int, float] = {}
        dc = self.doc_code
        for d, s in score.items():
            ci = dc[d]
            if s > best.get(ci, 0.0):
                best[ci] = s
        return best
