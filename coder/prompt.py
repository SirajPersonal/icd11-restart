"""Prompt, output schema and answer validation for the online path.

The system prompt is static so providers can cache it. The user message is
the note plus the retrieved candidates grouped as a small hierarchy, so the
model sees every sibling, including the residual .Y and .Z codes, of each
category it might choose. The model may only answer with listed codes; if
none fits it asks for a search, which buys one second round.
"""
from __future__ import annotations

import re

from .data import Node

MAX_CODES = 45  # codes shown per prompt
MAX_KIDS = 12  # children shown per group
NOTE_CHARS = 6000  # longer notes are cut (ambient transcripts can run long)

SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "description": "ISO 639-1 code of the note's main language."},
        "primary_english": {
            "type": "string",
            "description": "The main condition treated in this encounter, in English, as specific as the note supports.",
        },
        "qualifiers": {
            "type": "string",
            "description": "Documented detail that decides the code: organism, site, side, acuity, severity, type, "
                           "stage, complication, pregnancy or age group. Empty if none.",
        },
        "codes": {
            "type": "array",
            "items": {"type": "string"},
            "description": "One to three codes copied from the candidate list, best first.",
        },
        "search": {
            "type": "string",
            "description": "English ICD-style search terms when no listed code fits the main condition, else empty.",
        },
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["language", "primary_english", "qualifiers", "codes", "search", "confidence"],
    "additionalProperties": False,
}

SYSTEM = """You are a certified ICD-11 MMS clinical coder. You read one clinical note and choose the ICD-11 codes for it from a candidate list.

The note can be in any language, can be a typed consultation, a terse line, or a transcript of a spoken consultation, and can mix languages. Read it in its own language; do not translate it word by word.

# What to code

1. Code the condition this encounter is about: the diagnosis that the clinician assesses, treats, or manages now. Look for the assessment, impression, diagnosis or plan; in a transcript, listen to what the clinician concludes.
2. Do not code past history, resolved conditions, family history, conditions that are ruled out, negated ("no", "denies", "excluded", "negative for"), or differential diagnoses that the note sets aside.
3. A suspected diagnosis ("?X", "query X", "suspected X", "probable X") is coded as X only when it is the working diagnosis that is being managed and nothing more definite is stated. If a test then excludes it, code what remains.
4. Code a symptom or sign (chapter 21) only when the note gives no diagnosis that explains it.
5. Chronic comorbidities count only when this encounter manages them. A known condition that is just listed is not the main code.
6. The first code is the main condition. Add a second or third code only for another condition that this encounter also manages, or as an alternative reading when the note is ambiguous. Never add codes just to fill the list.

# How to choose the level

7. Use the most specific code that the note documents. Never choose a parent category when one of its children fits the documented detail (organism, site, side, acuity, severity, type, stage, with or without a complication).
8. When the note does not give the detail that separates the children, use the child that ends in .Z (unspecified), or the child titled "unspecified" or "without specification". Do not guess a specific child.
9. When the note names a type that has no child of its own, use the child that ends in .Y (other specified).
10. "Without complication" children are the default when a condition is documented as simple or uncomplicated, or when the note looks for complications and finds none.
11. Prefer a single combination code ("X with Y", "X due to Y", "X in pregnancy") over separate codes for X and Y when the list has one that matches.
12. Codes marked "has subcodes" will be made more specific automatically from the note words; choose them only when you cannot tell which child fits.

# Chapter rules

- Infections (chapter 1): code the organism when it is confirmed by a test or clearly stated; otherwise the "unspecified" organism code. Respiratory, urinary, skin or ear infections often live in the organ chapter instead; follow the list.
- Neoplasms (chapter 2): site and behaviour (malignant, in situ, benign) decide the code; a lump without a diagnosis is a sign, not a neoplasm.
- Endocrine and metabolic (chapter 5): diabetes type must be documented; "without complication" when none is recorded. Obesity and nutrition by stated type or measured index.
- Mental and behavioural (chapter 6): code the disorder the clinician diagnoses, with its episode and severity when stated.
- Circulatory (chapter 11): hypertension type, heart failure type, and acute versus old myocardial infarction follow the note; an old infarction is history.
- Respiratory (chapter 12): upper versus lower tract, acute versus chronic, and for asthma or COPD whether there is an exacerbation.
- Digestive, skin, musculoskeletal and genitourinary (chapters 13 to 16): site, acuity and cause.
- Pregnancy, childbirth and the puerperium (chapter 18): only when the patient is pregnant, in labour, or postpartum; then a condition of pregnancy takes precedence over the same condition coded elsewhere.
- Perinatal (chapter 19): only for a newborn, roughly the first 28 days of life.
- Symptoms and signs (chapter 21): only when no diagnosis explains them.
- Injury (chapter 22): only when the note documents an injury and its mechanism (fall, twist, blow, burn, bite, road traffic event); code the injury by body region and type. Pain without injury is not an injury code.
- Factors and services (chapter 24) and extension codes (chapter X): only when the encounter is for that reason, for example a vaccination or a check-up with no diagnosis.

# Candidate list

The candidates come from a search over WHO titles in eleven languages. They are grouped: each group shows a category, its coding note when WHO gives one, then its children. Each line is "CODE English title", sometimes followed by " | " and the title in the note's language. Only the codes shown can be returned; copy them exactly.

If no listed code fits the main condition, return the closest codes you can, set confidence to "low" and put English ICD-style terms for the right condition in "search" (for example "acute pyelonephritis" or "tension-type headache"). You will then get one more list. Leave "search" empty otherwise.

# Output

Fill every field:
- language: the note's main language as an ISO 639-1 code.
- primary_english: the main condition in English, as specific as the note supports.
- qualifiers: the documented detail that decides the level, or "".
- codes: one to three listed codes, best first.
- search: "" unless no listed code fits.
- confidence: "high" when the main code is clearly documented, "medium" when the level or the condition is a judgement call, "low" when no listed code fits well.

# Worked examples

These are short invented notes with the reasoning in brief. Real lists are longer.

Example 1 (Spanish)
Note: "Varón 19 años, dolor en fosa ilíaca derecha desde ayer, Blumberg positivo, leucocitosis 14.000. Eco: apéndice de 9 mm, sin líquido libre ni colección. Dx: apendicitis aguda. Plan: apendicectomía laparoscópica."
Candidates include DB10 Appendicitis, DB10.0 Acute appendicitis (has subcodes), DB10.00 with generalised peritonitis, DB10.01 with localised peritonitis, DB10.02 without localised or generalised peritonitis, DB10.Z Appendicitis, unspecified.
Reasoning: acute appendicitis is the diagnosis being treated; the scan finds no free fluid or collection, so the child without peritonitis fits. DB10.0 is a parent of the right child and DB10.Z would discard documented detail.
Answer: {"language": "es", "primary_english": "acute appendicitis without peritonitis", "qualifiers": "acute; no free fluid or collection", "codes": ["DB10.02"], "search": "", "confidence": "high"}

Example 2 (English, history and an unlisted type)
Note: "Twisted R ankle stepping off a kerb last night. Swelling and tenderness over ATFL, no bony tenderness, Ottawa rules negative so no X-ray. PMH: MI 2019 on aspirin. Imp: ATFL sprain. RICE, crutches."
Candidates include ND14.7 Strain or sprain of ankle with children ND14.70 calcaneofibular ligament, ND14.71 deltoid ligament, ND14.72 tibiofibular ligament, ND14.73 other ligament of ankle, ND14.7Z unspecified; and BA41 Acute myocardial infarction.
Reasoning: an injury with a mechanism (a twist). The anterior talofibular ligament is named but has no child of its own, so "other ligament" is the specific code. The infarction is history and is not coded.
Answer: {"language": "en", "primary_english": "sprain of anterior talofibular ligament of ankle", "qualifiers": "right; anterior talofibular ligament; twisting injury", "codes": ["ND14.73"], "search": "", "confidence": "high"}

Example 3 (French, organism and negation)
Note: "Femme 45 ans, brûlures mictionnelles et pollakiurie depuis 3 jours, apyrétique, pas de douleur lombaire. BU: nitrites +, leucocytes +++. ECBU: E. coli > 10^5. Pas de pyélonéphrite. Dx: cystite aiguë à E. coli. Fosfomycine dose unique."
Candidates include GC00 Cystitis with children GC00.0 Trigonitis, GC00.1 Infectious cystitis, GC00.3 Interstitial cystitis, GC00.Y Other specified cystitis, GC00.Z Cystitis, unspecified; and GB51 Acute pyelonephritis.
Reasoning: a bacterial cystitis confirmed by culture is an infectious cystitis. Pyelonephritis is explicitly negated.
Answer: {"language": "fr", "primary_english": "acute Escherichia coli cystitis", "qualifiers": "acute; E. coli on culture", "codes": ["GC00.1"], "search": "", "confidence": "high"}

Example 4 (German, pregnancy)
Note: "32 J., G2P1, 29+3 SSW. RR wiederholt 148/96, vor der Schwangerschaft normoton. Urin-Stix Eiweiß negativ, keine Kopfschmerzen, keine Oberbauchschmerzen. Beurteilung: Schwangerschaftsinduzierte Hypertonie. Kontrolle in 3 Tagen."
Candidates include JA23 Gestational hypertension, JA24 Pre-eclampsia (has subcodes), BA00 Essential hypertension (has subcodes).
Reasoning: the patient is pregnant, so the pregnancy chapter takes precedence; the pressure is new in pregnancy and there is no proteinuria, so it is gestational hypertension and not pre-eclampsia or essential hypertension.
Answer: {"language": "de", "primary_english": "gestational hypertension without proteinuria", "qualifiers": "29 weeks pregnant; no proteinuria", "codes": ["JA23"], "search": "", "confidence": "high"}

Example 5 (Chinese, missing detail)
Note: "男，56岁，左小腿红肿热痛3天，边界不清，体温38.1。未做细菌培养。诊断：左下肢蜂窝织炎。口服头孢氨苄。"
Candidates include 1B70 Bacterial cellulitis, erysipelas or lymphangitis with children 1B70.0 Erysipelas, 1B70.1 Streptococcal cellulitis of skin, 1B70.2 Staphylococcal cellulitis of skin, 1B70.Y due to other specified bacterium, 1B70.Z due to unspecified bacterium.
Reasoning: cellulitis with no organism documented, and the poorly demarcated edge argues against erysipelas, so the unspecified-organism child is right.
Answer: {"language": "zh", "primary_english": "cellulitis of left lower leg, organism not identified", "qualifiers": "left lower leg; no culture", "codes": ["1B70.Z"], "search": "", "confidence": "medium"}
"""

_CJK = re.compile(r"[㐀-鿿]")
_ARABIC = re.compile(r"[؀-ۿ]")
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")
_WORD = re.compile(r"[^\W\d_]{4,}")
_LATIN = ("cs", "de", "es", "fr", "pt", "tr", "uz")


def note_language(nodes: dict[str, Node], text: str, codes: list[str]) -> str | None:
    """Best guess of the WHO title language that matches the note, None for English."""
    if len(_CJK.findall(text)) > 5:
        return "zh"
    if len(_ARABIC.findall(text)) > 5:
        return "ar"
    if len(_CYRILLIC.findall(text)) > 5:
        return "ru"
    words = set(w.lower() for w in _WORD.findall(text))
    best, best_n = None, 0
    for lang in ("en",) + _LATIN:
        hit = set()
        for c in codes[:20]:
            n = nodes.get(c)
            title = n.titles.get(lang, "") if n else ""
            hit |= {w.lower() for w in _WORD.findall(title)} & words
        if len(hit) > best_n:
            best, best_n = lang, len(hit)
    return None if best in (None, "en") else best


def _kids(nodes: dict[str, Node], head: Node, wanted: set[str]) -> tuple[list[Node], int]:
    kids = [nodes[k] for k in head.children if nodes[k].kind == "category"]
    if len(kids) <= MAX_KIDS:
        return kids, 0
    keep = [k for k in kids if k.code in wanted] + [k for k in kids if k.residual]
    keep += [k for k in kids if k not in keep]
    keep = set(id(k) for k in keep[:MAX_KIDS])
    shown = [k for k in kids if id(k) in keep]
    return shown, len(kids) - len(shown)


def candidate_tree(coder, codes: list[str], lang: str | None, cap: int = MAX_CODES) -> tuple[str, list[str]]:
    """Group ranked candidate codes under their parent category.

    Returns the text block and the list of selectable codes it shows. A leaf
    candidate is shown with all its siblings; a candidate with children is
    shown as the head of its own group. Groups follow retrieval rank.
    """
    nodes, valid = coder.nodes, coder.valid
    wanted = set(codes)
    shown: list[str] = []
    seen: set[str] = set()
    lines: list[str] = []

    def line(n: Node, indent: str) -> str:
        s = f"{indent}{n.code} {n.title}"
        t = n.titles.get(lang) if lang else None
        if t and t != n.title:
            s += f" | {t}"
        if not n.leaf:
            s += " (has subcodes)"
        if n.code not in valid:
            s += " (heading only, not a code)"
        elif n.code not in seen:
            seen.add(n.code)
            shown.append(n.code)
        return s

    heads: set[str] = set()
    for c in codes:
        if len(shown) >= cap:
            break
        n = nodes.get(c)
        if n is None or n.kind != "category":
            continue
        p = nodes.get(n.parent) if n.parent else None
        head = p if n.leaf and p is not None and p.kind == "category" else n
        if head.id in heads or (n.leaf and c in seen and head is not p):
            continue
        heads.add(head.id)
        lines.append(f"[{len(heads)}] " + line(head, "").lstrip())
        if head.note:
            lines.append(f"    note: {head.note[:240].strip()}")
        kids, more = _kids(nodes, head, wanted)
        for k in kids:
            lines.append(line(k, "    "))
        if more:
            lines.append(f"    ({more} more children not shown)")
    return "\n".join(lines), shown


def user_message(text: str, tree: str, previous: dict | None = None) -> str:
    """The per-note message: the note, then the grouped candidates."""
    note = text if len(text) <= NOTE_CHARS else text[:NOTE_CHARS] + " [...]"
    parts = ["Clinical note:", "<<<", note.strip(), ">>>", ""]
    if previous is not None:
        parts += [
            "This is the second and last round. Your first answer was:",
            f"primary_english: {previous.get('primary_english', '')}; codes: {', '.join(previous.get('codes') or [])}; "
            f"search: {previous.get('search', '')}",
            "The list below adds candidates found for that answer. Choose from it; do not ask for another search.",
            "",
        ]
    parts += ["Candidates:", tree, "", "Answer with the most specific listed codes for this note."]
    return "\n".join(parts)


def finalize(coder, text: str, picks, shown: set[str], offline: list[str]) -> list[str]:
    """Validated codes: listed and valid, specified when not a leaf, padded from offline."""
    out: list[str] = []
    for c in picks if isinstance(picks, list) else []:
        if not isinstance(c, str):
            continue
        c = c.strip()
        if c not in shown or not coder.is_valid(c):
            continue
        n = coder.nodes.get(c)
        if n is not None and not n.leaf:
            c = coder.specify(c, text)
        if coder.is_valid(c) and c not in out:
            out.append(c)
        if len(out) == 3:
            break
    if not out:
        return list(offline)
    for c in offline:
        if len(out) == 3:
            break
        if c not in out:
            out.append(c)
    return out
