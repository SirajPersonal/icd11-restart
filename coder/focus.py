"""Find the diagnosis region of a note and remove negated mentions.

All functions here work on folded text (see coder.text.fold).

focus_segments() returns weighted pieces of the note that state the diagnosis:
headers such as "A:", "Imp:", "Dx:", "Diagnosis:" in the 11 WHO languages and
Swahili, inline cues such as "diagnosis is", "this is", "consistent with", and
for ambient transcripts the clinician's concluding turns.

negate() blanks negated or excluded mentions ("no cough", "malaria excluded",
"sin fiebre", "pas de", "无发热") so they do not count as evidence.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- negation

# Words that end the scope of a negation cue.
_BOUNDARY = r"[.;,\n!?，、。；：！？:]|\b(?:but|however|except|although|pero|aunque|mais|aber|jedoch|mas|porem|но|однако|ama|fakat|ancak|ale|lakini|biroq|lekin)\b|لكن|但|但是"
_BOUNDARY_RE = re.compile(_BOUNDARY)

# Cues that negate what follows, up to the next boundary.
_PRE = [
    # en
    r"no", r"not", r"denies", r"denied", r"deny", r"without", r"nil", r"negative for",
    r"free of", r"absence of", r"never", r"none", r"neither", r"nor", r"w/o",
    # es / pt
    r"sin", r"niega", r"negativo para", r"ausencia de", r"nao", r"sem", r"nega", r"nunca",
    # fr
    r"pas de", r"pas d", r"sans", r"aucun", r"aucune", r"absence d", r"nie", r"ni",
    # de
    r"kein", r"keine", r"keinen", r"keiner", r"keinem", r"keines", r"nicht", r"ohne",
    # ru (folded: й -> и)
    r"нет", r"не", r"без", r"отрицает", r"отсутствие", r"отсутствуют", r"ни",
    # cs
    r"bez", r"nema", r"neguje", r"zadny", r"zadna", r"zadne",
    # tr / uz
    r"hic", r"yoq", r"emas",
    # sw
    r"hakuna", r"hana", r"bila", r"hapana", r"sina", r"hajawahi",
]
_PRE_NONWORD = [
    # ar (optional attached wa- "and")
    r"و?لا", r"و?بدون", r"و?ليس", r"و?عدم", r"و?ينفي", r"و?نفي", r"و?غير",
    # zh
    r"无", r"没有", r"否认", r"未见", r"未发现", r"未闻及", r"排除",
]
# Cues that negate the words just before them (within the clause).
_POST = [
    r"excluded", r"ruled out", r"r/o'?d", r"negative", r"neg", r"unlikely", r"absent",
    r"not detected", r"not seen", r"not found",
    r"descartad[oa]s?", r"negativ[oa]s?", r"exclu[e]?s?", r"ecarte[e]?s?", r"negatif|negative?s?",
    r"ausgeschlossen", r"negativ", r"unauffallig",
    r"исключен[аоы]?", r"отрицательн\w*", r"не выявлен\w*", r"не подтвержден\w*",
    r"vyloucen[aoy]?", r"negativni",
    r"yok", r"degil", r"dislandi", r"yo'?q",
    r"hasi",
]
_POST_NONWORD = [r"阴性", r"已排除", r"سلبي", r"مستبعد", r"سلبية"]
_POST_BACK = 5  # how many tokens before a post-cue are negated

_PRE_RE = re.compile(r"(?<!\w)(?:" + "|".join(_PRE) + r")(?!\w)|(?:" + "|".join(_PRE_NONWORD) + r")")
_POST_RE = re.compile(r"(?<!\w)(?:" + "|".join(_POST) + r")(?!\w)|(?:" + "|".join(_POST_NONWORD) + r")")
_WORD = re.compile(r"[^\W_]+")


def negate(folded: str) -> str:
    """Return folded text of the same length with negated spans blanked."""
    chars = list(folded)

    def blank(a: int, b: int) -> None:
        for i in range(a, b):
            if chars[i] != "\n":
                chars[i] = " "

    for m in _PRE_RE.finditer(folded):
        b = _BOUNDARY_RE.search(folded, m.end())
        blank(m.start(), b.start() if b else len(folded))
    for m in _POST_RE.finditer(folded):
        # clause start: last boundary before the cue
        start = 0
        for b in _BOUNDARY_RE.finditer(folded, 0, m.start()):
            start = b.end()
        words = list(_WORD.finditer(folded, start, m.start()))
        if words:
            a = words[max(0, len(words) - _POST_BACK)].start()
            blank(a, m.end())
    return "".join(chars)


# ---------------------------------------------------------------- focus

_HEADERS = [
    # en
    r"a", r"a/p", r"ap", r"a&p", r"imp", r"impression", r"clinical impression", r"assessment",
    r"assessment and plan", r"dx", r"diagnosis", r"diagnoses", r"working diagnosis",
    r"final diagnosis", r"provisional diagnosis", r"principal diagnosis", r"primary diagnosis",
    r"discharge diagnosis", r"conclusion",
    # es / pt / fr / de
    r"diagnostico", r"diagnosticos", r"impresion diagnostica", r"impresion", r"juicio clinico",
    r"diagnostic", r"diagnostics", r"conclusion", r"diagnose", r"diagnosen", r"beurteilung",
    r"hipotese diagnostica", r"avaliacao", r"evaluacion", r"valoracion",
    # ru / cs / tr / uz / sw
    r"диагноз", r"заключение", r"ds", r"diagnoza", r"zaver", r"tani", r"on tani", r"tashxis",
    r"utambuzi", r"tathmini",
]
_HEADERS_NONWORD = [r"التشخيص", r"تشخيص", r"الانطباع", r"诊断", r"初步诊断", r"临床诊断", r"印象"]
_HEADER_RE = re.compile(
    r"(?:^|(?<=\n)|(?<=\. ))[ \t\-*•\d.)]*(?:(?:" + "|".join(_HEADERS) + r")(?!\w)|(?:"
    + "|".join(_HEADERS_NONWORD) + r"))[ \t]*[:\-–]+",
    re.M,
)
# Inline "Dx viral URTI" style without a colon.
_INLINE_HEAD_RE = re.compile(r"(?<!\w)(?:dx|diagnosis|imp|impression|diagnosed with|diagnosed as)[ \t]+(?=\w)")
_PLAN_RE = re.compile(
    r"(?:^|\s)(?:p|plan|rx|mx|tx|management|treatment|tratamiento|plan de manejo|traitement|"
    r"therapie|procedere|tratamento|план|лечение|plan|tedavi|davolash|matibabu|mpango|"
    r"علاج|خطة|治疗|处理)[ \t]*:"
)

# Inline phrases that introduce a diagnosis in prose or speech.
_CUES = [
    r"diagnosis is", r"the diagnosis is", r"this is", r"this is likely", r"so this is", r"it'?s",
    r"it is", r"you have", r"what you have is", r"we call (?:it|this)", r"i think (?:this|it) is",
    r"i think you have", r"looks like", r"consistent with", r"in keeping with", r"suggestive of",
    r"compatible with", r"confirms", r"confirmed", r"shows?", r"showing", r"means",
    r"you'?ve got", r"you have got", r"(?:is|it'?s) called", r"which is",
    r"se trata de", r"compatible con", r"diagnostico de", r"tiene", r"usted tiene",
    r"il s'?agit d'?(?:une?)?", r"compatible avec", r"vous avez", r"es handelt sich um",
    r"vereinbar mit", r"sie haben", r"trata-se de", r"compativel com", r"voce tem",
    r"у вас", r"это", r"jedna se o", r"mate", r"sizde", r"sizda", r"una ugonjwa wa",
]
_CUES_NONWORD = [r"考虑", r"诊断为", r"您患有", r"你得了", r"لديك", r"هذا"]
_CUE_RE = re.compile(r"(?<!\w)(?:" + "|".join(_CUES) + r")(?!\w)|(?:" + "|".join(_CUES_NONWORD) + r")")

_SPEAKER_RE = re.compile(r"^[ \t]*([^\W\d_][\w .]{0,20}?)[ \t]*:", re.M)
_CLINICIAN = re.compile(
    r"^(?:doctor|dr|clinician|physician|provider|daktari|medico|medecin|arzt|arztin|"
    r"врач|doktor|lekar|lekarka|shifokor|nurse|co|clinical officer|الطبيب|طبيب|医生|大夫)\b"
)

_SENT_END = re.compile(r"(?<![^\w]\w)(?<!^\w)[.!?。！？](?=\s|$)|\n")


def _sentence_end(text: str, pos: int) -> int:
    m = _SENT_END.search(text, pos)
    return m.start() if m else len(text)


def _header_segments(folded: str) -> list[str]:
    segs = []
    for m in _HEADER_RE.finditer(folded):
        end = folded.find("\n", m.end())
        end = len(folded) if end < 0 else end
        p = _PLAN_RE.search(folded, m.end(), end)
        if p:
            end = p.start()
        seg = folded[m.end():end].strip()
        if seg:
            segs.append(seg)
    for m in _INLINE_HEAD_RE.finditer(folded):
        seg = folded[m.end():_sentence_end(folded, m.end())].strip()
        if seg:
            segs.append(seg)
    return segs


def clinician_turns(folded: str) -> list[str] | None:
    """Clinician turns of a transcript in order, or None if it is not one."""
    turns, cur = [], None
    speakers = 0
    for line in folded.split("\n"):
        m = _SPEAKER_RE.match(line)
        if m:
            speakers += 1
            who = m.group(1).strip()
            cur = bool(_CLINICIAN.match(who))
            if cur:
                turns.append(line[m.end():].strip())
        elif cur and line.strip() and turns:
            turns[-1] += " " + line.strip()
    return turns if speakers >= 3 and turns else None


def _cue_segments(text: str) -> list[str]:
    out = []
    for m in _CUE_RE.finditer(text):
        seg = text[m.end():_sentence_end(text, m.end())].strip(" ,:-")
        if seg:
            out.append(seg)
    return out


def focus_segments(folded: str) -> list[tuple[str, float]]:
    """Weighted diagnosis pieces of a folded note, most important first.

    Weights: first header 1.0, later headers 0.8, inline cues in the
    clinician's last turns 0.9 and elsewhere 0.6, fallback last turns 0.6.
    An empty list means no diagnosis region was found.
    """
    segs: list[tuple[str, float]] = []
    heads = _header_segments(folded)
    for i, s in enumerate(heads):
        segs.append((s, 1.0 if i == 0 else 0.8))
    turns = clinician_turns(folded)
    if turns is not None:
        late = turns[-3:]
        cues = [c for t in late for c in _cue_segments(t)]
        segs.extend((c, 0.9) for c in cues)
        if not heads and not cues:
            segs.extend((t, 0.6) for t in late)
    elif not heads:
        segs.extend((c, 0.6) for c in _cue_segments(folded))
    return segs
