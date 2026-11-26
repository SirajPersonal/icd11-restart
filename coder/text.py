"""Text normalisation and tokenisation shared by the index and the queries.

fold() gives NFKC, casefolded, accent-free text.
tokens() splits folded text into word tokens for Latin, Cyrillic and Arabic
scripts and into character bigrams for CJK runs, with a light, symmetric
spelling normalisation (British/American, plurals) for Latin words.
"""
from __future__ import annotations

import re
import unicodedata

_CJK = "぀-ヿ㐀-䶿一-鿿豈-﫿"
_TOKEN = re.compile(rf"[{_CJK}]+|[^\W_]+")
_CJK_RUN = re.compile(rf"[{_CJK}]")
_LATIN = re.compile(r"[a-z]")

# Spelling variants folded on both sides of the match.
_SPELL = (("ae", "e"), ("oe", "e"))
_KEEP_S = ("ss", "us", "is", "ys", "as", "os")

STOPWORDS = frozenset(
    "a an and or of the to in on at by for with without due as from other "
    "specified unspecified not elsewhere classified than certain".split()
)
# Words that say nothing about which condition a title names.
WEAK = frozenset("unspecified specified other elsewhere classified nos type".split())


def fold(text: str) -> str:
    """NFKC, casefold and strip combining marks (accents, harakat)."""
    s = unicodedata.normalize("NFKC", text).casefold()
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = unicodedata.normalize("NFC", s)
    return s.replace("ı", "i").replace("’", "'").replace("ʻ", "'").replace("‘", "'")


def norm_word(w: str) -> str:
    """Symmetric light normalisation of one folded Latin word."""
    if not _LATIN.match(w):
        return w
    for a, b in _SPELL:
        if a in w:
            w = w.replace(a, b)
    if len(w) > 5 and w.endswith("our"):
        w = w[:-3] + "or"
    if len(w) > 5 and w.endswith(("sses", "xes", "ches", "shes")):
        return w[:-2]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s") and not w.endswith(_KEEP_S):
        w = w[:-1]
    return w


def is_cjk(tok: str) -> bool:
    return bool(_CJK_RUN.match(tok))


def raw_tokens(folded: str) -> list[tuple[str, int]]:
    """(token, start offset) pairs of already folded text; CJK runs kept whole."""
    return [(m.group(), m.start()) for m in _TOKEN.finditer(folded)]


def split_cjk(run: str) -> list[str]:
    """Character bigrams of a CJK run (a lone character stays a unigram)."""
    if len(run) == 1:
        return [run]
    return [run[i:i + 2] for i in range(len(run) - 1)]


def tokens(text: str, folded: bool = False) -> list[str]:
    """Index/query tokens of text (folds it first unless folded=True)."""
    s = text if folded else fold(text)
    out: list[str] = []
    for tok, _ in raw_tokens(s):
        if is_cjk(tok):
            out.extend(split_cjk(tok))
        else:
            out.append(norm_word(tok))
    return out


def content_tokens(text: str, folded: bool = False) -> list[str]:
    """tokens() without stopwords."""
    return [t for t in tokens(text, folded) if t not in STOPWORDS]


def char_ngrams(text: str, n: int = 4, folded: bool = False) -> list[str]:
    """Character n-grams over the normalised words, each word padded with spaces."""
    return grams(tokens(text, folded), n)


def grams(toks: list[str], n: int = 4) -> list[str]:
    """Character n-grams of already normalised tokens (stopwords skipped)."""
    out: list[str] = []
    for t in toks:
        if t in STOPWORDS:
            continue
        if is_cjk(t):
            out.append(t)
            continue
        w = f" {t} "
        if len(w) <= n:
            out.append(w)
        else:
            out.extend(w[i:i + n] for i in range(len(w) - n + 1))
    return out
