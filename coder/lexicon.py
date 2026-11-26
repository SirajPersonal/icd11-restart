"""Clinical abbreviations and lay or eponym terms, expanded to ICD-11 wording.

These are general clinical shorthand tables, not rules for particular notes.
expand() inserts the expansion right after the term ("URTI" becomes
"URTI (acute upper respiratory infection)"), so the position of the term in
the note, and therefore its focus weight and negation scope, is unchanged.

ABBREV is matched case-sensitively on the raw text (so "PET" is not "pet");
PHRASES is matched on folded text (see coder.text.fold).
"""
from __future__ import annotations

import re

from .text import fold

ABBREV: dict[str, str] = {
    # cardiovascular
    "HTN": "essential hypertension", "IHD": "ischaemic heart disease", "CAD": "coronary artery disease",
    "ACS": "acute coronary syndrome", "MI": "myocardial infarction",
    "STEMI": "acute ST elevation myocardial infarction",
    "NSTEMI": "acute non-ST elevation myocardial infarction",
    "AF": "atrial fibrillation", "Afib": "atrial fibrillation", "AFib": "atrial fibrillation",
    "SVT": "supraventricular tachycardia", "VT": "ventricular tachycardia",
    "CCF": "congestive heart failure", "CHF": "congestive heart failure",
    "HF": "heart failure", "HFrEF": "heart failure with reduced ejection fraction",
    "HFpEF": "heart failure with preserved ejection fraction",
    "DVT": "deep vein thrombosis", "VTE": "venous thromboembolism",
    "PVD": "peripheral vascular disease", "PAD": "peripheral arterial disease",
    "RHD": "rheumatic heart disease", "CVA": "stroke", "TIA": "transient ischaemic attack",
    "AAA": "abdominal aortic aneurysm",
    # respiratory
    "URTI": "acute upper respiratory infection", "URI": "acute upper respiratory infection",
    "LRTI": "lower respiratory tract infection", "CAP": "community acquired pneumonia",
    "HAP": "hospital acquired pneumonia", "COPD": "chronic obstructive pulmonary disease",
    "AECOPD": "chronic obstructive pulmonary disease with acute exacerbation",
    "TB": "tuberculosis", "PTB": "pulmonary tuberculosis", "EPTB": "extrapulmonary tuberculosis",
    "MDR-TB": "multidrug-resistant tuberculosis", "OSA": "obstructive sleep apnoea",
    "ARDS": "acute respiratory distress syndrome", "RSV": "respiratory syncytial virus",
    # gastrointestinal
    "GERD": "gastro-oesophageal reflux disease", "GORD": "gastro-oesophageal reflux disease",
    "PUD": "peptic ulcer", "IBS": "irritable bowel syndrome", "IBD": "inflammatory bowel disease",
    "UC": "ulcerative colitis", "AGE": "acute gastroenteritis", "GI": "gastrointestinal", "UGIB": "upper gastrointestinal haemorrhage",
    "LGIB": "lower gastrointestinal haemorrhage", "NAFLD": "non-alcoholic fatty liver disease",
    "MASLD": "metabolic dysfunction-associated steatotic liver disease",
    "H. pylori": "Helicobacter pylori",
    # renal / urological
    "UTI": "urinary tract infection", "AKI": "acute kidney failure", "ARF": "acute kidney failure",
    "CKD": "chronic kidney disease", "ESRD": "end stage renal disease",
    "BPH": "benign prostatic hyperplasia", "LUTS": "lower urinary tract symptoms",
    # endocrine / metabolic
    "DM": "diabetes mellitus", "T1DM": "type 1 diabetes mellitus", "T2DM": "type 2 diabetes mellitus",
    "T1D": "type 1 diabetes mellitus", "T2D": "type 2 diabetes mellitus",
    "DM1": "type 1 diabetes mellitus", "DM2": "type 2 diabetes mellitus",
    "IDDM": "type 1 diabetes mellitus", "NIDDM": "type 2 diabetes mellitus",
    "GDM": "gestational diabetes mellitus", "DKA": "diabetic ketoacidosis",
    "HHS": "hyperosmolar hyperglycaemic state", "PCOS": "polycystic ovary syndrome",
    "SAM": "severe acute malnutrition", "MAM": "moderate acute malnutrition",
    "IFG": "impaired fasting glucose", "IGT": "impaired glucose tolerance",
    # infections
    "HIV": "human immunodeficiency virus disease", "AIDS": "human immunodeficiency virus disease",
    "PLHIV": "human immunodeficiency virus disease", "STI": "sexually transmitted infection",
    "STD": "sexually transmitted infection", "PID": "pelvic inflammatory disease",
    "BV": "bacterial vaginosis", "HSV": "herpes simplex", "VZV": "varicella zoster",
    "HBV": "hepatitis B", "HCV": "hepatitis C", "COVID": "COVID-19",
    "MRSA": "methicillin resistant Staphylococcus aureus", "SSTI": "skin and soft tissue infection",
    # musculoskeletal
    "OA": "osteoarthritis", "RA": "rheumatoid arthritis", "SLE": "systemic lupus erythematosus",
    "LBP": "low back pain", "PMR": "polymyalgia rheumatica",
    # neuro / mental
    "GTCS": "generalised tonic-clonic seizure",
    "ADHD": "attention deficit hyperactivity disorder",
    "MDD": "depressive disorder", "GAD": "generalised anxiety disorder",
    "PTSD": "post traumatic stress disorder", "OCD": "obsessive-compulsive disorder",
    "AUD": "alcohol use disorder", "TBI": "traumatic brain injury",
    # obstetrics / gynaecology
    "PET": "pre-eclampsia", "PIH": "gestational hypertension", "PPH": "postpartum haemorrhage",
    "APH": "antepartum haemorrhage", "PROM": "premature rupture of membranes",
    "PPROM": "preterm premature rupture of membranes", "IUFD": "intrauterine fetal death",
    "IUGR": "fetal growth restriction", "ANC": "antenatal care supervision of pregnancy",
    "HELLP": "HELLP syndrome", "AUB": "abnormal uterine bleeding",
    # ENT / eye / skin
    "AOM": "acute otitis media", "OME": "otitis media with effusion",
    "CSOM": "chronic suppurative otitis media", "BCC": "basal cell carcinoma",
    "SCC": "squamous cell carcinoma",
    # haematology / oncology
    "IDA": "iron deficiency anaemia", "SCD": "sickle cell disease", "ITP": "immune thrombocytopenia",
    "AML": "acute myeloid leukaemia",
    "CML": "chronic myeloid leukaemia", "CLL": "chronic lymphocytic leukaemia",
    "NHL": "non-Hodgkin lymphoma",
}

# Lay, regional or eponym terms (folded keys) -> ICD-11 wording.
PHRASES: dict[str, str] = {
    "high blood pressure": "hypertension",
    "sugar disease": "diabetes mellitus", "sugar": "glucose",
    "low sugar": "hypoglycaemia", "hypo": "hypoglycaemia", "hypos": "hypoglycaemia",
    "heart attack": "myocardial infarction", "heart failure": "heart failure",
    "jiggers": "tungiasis", "jigger": "tungiasis", "chigoe": "tungiasis",
    "bilharzia": "schistosomiasis", "bilharziasis": "schistosomiasis",
    "urinary bilharzia": "schistosomiasis due to schistosoma haematobium",
    "intestinal bilharzia": "schistosomiasis due to schistosoma mansoni",
    "thrush": "candidosis", "oral thrush": "candidosis of oral mucous membranes",
    "vaginal thrush": "vulvovaginal candidosis", "yeast infection": "candidosis",
    "ringworm": "dermatophytosis tinea", "athlete's foot": "tinea pedis",
    "frozen shoulder": "adhesive capsulitis of shoulder",
    "tennis elbow": "lateral epicondylitis", "golfer's elbow": "medial epicondylitis",
    "graves": "thyrotoxicosis with diffuse goitre", "graves disease": "thyrotoxicosis with diffuse goitre",
    "graves' disease": "thyrotoxicosis with diffuse goitre",
    "hashimoto": "autoimmune thyroiditis", "hashimoto's": "autoimmune thyroiditis",
    "miscarriage": "spontaneous abortion", "threatened miscarriage": "threatened abortion",
    "chickenpox": "varicella", "chicken pox": "varicella", "shingles": "zoster",
    "german measles": "rubella", "whooping cough": "pertussis", "lockjaw": "tetanus",
    "glandular fever": "infectious mononucleosis", "mono": "infectious mononucleosis",
    "flu": "influenza", "the flu": "influenza", "common cold": "acute nasopharyngitis",
    "head cold": "acute nasopharyngitis",
    "pink eye": "conjunctivitis", "stye": "hordeolum", "lazy eye": "amblyopia",
    "glue ear": "otitis media with effusion", "swimmer's ear": "otitis externa",
    "hay fever": "allergic rhinitis", "heartburn": "gastro-oesophageal reflux",
    "reflux": "gastro-oesophageal reflux disease", "acid reflux": "gastro-oesophageal reflux disease",
    "stomach ulcer": "gastric ulcer", "piles": "haemorrhoids",
    "stomach flu": "gastroenteritis", "tummy bug": "gastroenteritis",
    "runny tummy": "diarrhoea", "loose stools": "diarrhoea", "bloody diarrhoea": "dysentery",
    "kidney stone": "calculus of kidney", "kidney stones": "calculus of kidney",
    "gallstones": "cholelithiasis", "gallstone": "cholelithiasis",
    "water on the lungs": "pleural effusion", "fits": "seizures",
    "febrile fit": "febrile seizure", "febrile convulsion": "febrile seizure",
    "slipped disc": "intervertebral disc displacement", "sciatica": "sciatica",
    "bed sore": "pressure ulcer", "bedsore": "pressure ulcer",
    "boil": "furuncle", "boils": "furuncle", "wart": "viral wart", "warts": "viral warts",
    "nappy rash": "diaper dermatitis", "diaper rash": "diaper dermatitis",
    "cradle cap": "seborrhoeic dermatitis of infancy", "eczema": "atopic dermatitis eczema",
    "hives": "urticaria", "itch mite": "scabies",
    "pinworm": "enterobiasis", "threadworm": "enterobiasis", "roundworm": "ascariasis",
    "hookworm": "hookworm disease", "tapeworm": "taeniasis",
    "sleeping sickness": "african trypanosomiasis", "river blindness": "onchocerciasis",
    "elephantiasis": "lymphatic filariasis", "kala-azar": "visceral leishmaniasis",
    "kala azar": "visceral leishmaniasis", "snail fever": "schistosomiasis",
    "dropsy": "oedema",
    "underactive thyroid": "hypothyroidism", "overactive thyroid": "hyperthyroidism thyrotoxicosis",
    "hyperthyroidism": "thyrotoxicosis", "low thyroid": "hypothyroidism",
    "prediabetes": "intermediate hyperglycaemia", "pre-diabetes": "intermediate hyperglycaemia",
    "borderline diabetes": "intermediate hyperglycaemia",
    "raised fasting sugar": "impaired fasting glucose", "high sugar": "hyperglycaemia",
    "kwashiorkor": "kwashiorkor",
    "marasmus": "marasmus", "underweight": "underweight",
    "enlarged prostate": "benign prostatic hyperplasia",
    "prostate enlargement": "benign prostatic hyperplasia",
    "benign enlargement of the prostate": "benign prostatic hyperplasia",
    "water infection": "urinary tract infection", "bladder infection": "cystitis",
    "kidney infection": "pyelonephritis", "clap": "gonorrhoea", "the clap": "gonorrhoea",
    "pre-eclampsia": "pre-eclampsia", "preeclampsia": "pre-eclampsia", "toxaemia": "pre-eclampsia",
    "morning sickness": "nausea and vomiting of pregnancy",
    "anaemia in pregnancy": "anaemia complicating pregnancy",
    "fe def": "iron deficiency", "iron def": "iron deficiency",
    "baby blues": "postpartum depression", "after-birth bleeding": "postpartum haemorrhage",
    "period pain": "dysmenorrhoea", "period pains": "dysmenorrhoea",
    "heavy periods": "excessive menstruation", "fibroids": "leiomyoma of uterus",
    "fibroid": "leiomyoma of uterus", "change of life": "menopause",
    "wisdom tooth": "impacted tooth", "tooth decay": "dental caries",
    "gum disease": "periodontitis", "dental abscess": "periapical abscess",
    "tooth abscess": "periapical abscess",
    "bell's palsy": "facial nerve palsy", "bells palsy": "facial nerve palsy",
    "mini-stroke": "transient ischaemic attack", "mini stroke": "transient ischaemic attack",
    "pins and needles": "paraesthesia", "dizzy spell": "dizziness",
    "migraine": "migraine", "tension headache": "tension-type headache",
    "low mood": "depressive episode", "depression": "depressive episode",
    "drinking problem": "alcohol use disorder", "alcoholism": "alcohol dependence",
    "dementia": "dementia", "alzheimer's": "alzheimer disease", "parkinson's": "parkinson disease",
    "down syndrome": "down syndrome", "down's syndrome": "down syndrome",
    "blood clot": "thrombosis", "varicose veins": "varicose veins",
    "sickle cell": "sickle cell disease", "sickler": "sickle cell disease",
    "dog bite": "bite of dog", "snake bite": "venomous snake bite", "snakebite": "venomous snake bite",
    "bee sting": "bee sting", "burn": "burn", "sprained ankle": "sprain of ankle",
    "broken": "fracture", "fractured": "fracture", "broken arm": "fracture of arm",
    "broken leg": "fracture of leg",
    "allergic reaction": "allergic or hypersensitivity reaction",
    "anaphylactic shock": "anaphylaxis",
    "obese": "obesity", "overweight": "overweight",
    "sore throat": "pharyngitis", "strep throat": "streptococcal pharyngitis",
    "chest infection": "lower respiratory tract infection",
    "wheezy chest": "wheezing", "ear infection": "otitis media",
    "lazy bowel": "constipation", "worms": "intestinal helminthiasis",
    # clinical names for ICD-11 title wording (site, agent, course)
    "tinea capitis": "dermatophytosis of scalp", "tinea pedis": "dermatophytosis of foot",
    "athlete's foot": "dermatophytosis of foot", "tinea unguium": "dermatophytosis of nail",
    "onychomycosis": "dermatophytosis of nail", "tinea cruris": "genitocrural dermatophytosis",
    "tinea corporis": "dermatophytosis", "ringworm": "dermatophytosis", "tinea": "dermatophytosis",
    "amoebic dysentery": "acute intestinal amoebiasis", "amoebic colitis": "acute intestinal amoebiasis",
    "asthma attack": "asthma with exacerbation", "flare": "exacerbation", "flare-up": "exacerbation",
    "flare up": "exacerbation",
    "lymph node infection": "lymphadenitis", "infected lymph node": "lymphadenitis",
    "nickel": "metal", "chromium": "metal", "chromate": "metal", "cobalt": "metal",
    "peanut": "food", "groundnut": "food", "shellfish": "food", "tree nut": "food",
    "primigravida": "first pregnancy", "primigravid": "first pregnancy", "primip": "first pregnancy",
    "gestational diabetes": "diabetes mellitus arising in pregnancy",
    "leg": "lower limb", "calf": "lower limb", "thigh": "lower limb",
    "arm": "upper limb", "forearm": "upper limb",
    # common non-English lay terms
    "paludisme": "malaria paludisme", "palu": "malaria paludisme", "paludismo": "malaria",
    "malaria": "malaria", "homa": "fever", "kisukari": "diabetes mellitus",
    "shinikizo la damu": "hypertension", "kifua kikuu": "tuberculosis",
    "gripe": "influenza", "grippe": "influenza", "resfriado": "acute nasopharyngitis",
    "rhume": "acute nasopharyngitis", "erkaltung": "acute nasopharyngitis",
    "angine": "acute tonsillitis", "zuckerkrankheit": "diabetes mellitus",
    "bluthochdruck": "hypertension", "hipertension arterial": "hypertension",
    "hypertension arterielle": "hypertension", "tension arterielle elevee": "hypertension",
    "azucar alta": "hyperglycaemia", "tuberculose": "tuberculosis", "tuberculosis": "tuberculosis",
}

# Identity entries only mark a term as known; they add nothing to the query.
PHRASES = {k: v for k, v in PHRASES.items() if fold(k) != fold(v)}

_ABBR_RE = re.compile(
    r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(ABBREV, key=len, reverse=True)) + r")(?![\w-])"
)
_PHRASE_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(PHRASES, key=len, reverse=True)) + r")(?!\w)"
)


def expand(raw: str) -> str:
    """Return folded text with abbreviations and lay terms expanded in place."""
    s = _ABBR_RE.sub(lambda m: f"{m.group(1)} ({ABBREV[m.group(1)]})", raw)
    s = fold(s)
    return _PHRASE_RE.sub(lambda m: f"{m.group(1)} ({PHRASES[m.group(1)]})", s)
