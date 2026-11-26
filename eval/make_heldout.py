#!/usr/bin/env python3
"""Build eval/heldout_notes.jsonl, an independent generalisation (slice B) eval set.

The notes live below as data. Running this script:
  - checks every gold code exists in data/mms-2026-01.json,
  - checks every gold is a leaf (or is listed in JUSTIFIED_NONLEAF with a reason),
  - checks ids are unique and reports reuse of dev-set gold codes,
  - with --review, prints each gold's title, siblings and children for manual review,
  - prints counts by chapter, language and style, and writes the JSONL.

Usage: python eval/make_heldout.py [--review]
"""
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MMS = ROOT / "data" / "mms-2026-01.json"
DEV = ROOT / "data" / "dev_notes.jsonl"
OUT = ROOT / "eval" / "heldout_notes.jsonl"

# Non-leaf golds that are still correct (none at present). code -> reason
JUSTIFIED_NONLEAF = {}

T, S, A = "typed_consult", "short_consult", "ambient_transcript"

# (lang, style, gold codes, text)
NOTES = [
    # ---------------- 01 infectious ----------------
    ("en", S, ["1E91.0"], """62F c/o burning pain L flank x4/7, rash appeared yesterday. O/E grouped vesicles on erythematous base along L T10 dermatome, not crossing midline. No eye involvement. Known T2DM on metformin, BP 138/84. Imp: herpes zoster. Plan: acyclovir 800mg 5x/day x7/7, paracetamol, review if spreads."""),
    ("fr", T, ["1G04.0"], """Enfant de 9 ans amené par sa mère pour prurit généralisé à recrudescence nocturne depuis 3 semaines. Le petit frère se gratte aussi. Examen : sillons et papules excoriées des espaces interdigitaux, poignets et région ombilicale. Pas de surinfection, apyrétique. Diagnostic : gale commune. Traitement : perméthrine 5 % crème à J1 et J8 pour toute la famille, lavage du linge à 60 °C."""),
    ("es", A, ["1D20"], """Médico: ¿Desde cuándo tiene la fiebre?
Paciente: Desde hace tres días, doctor, con mucho dolor detrás de los ojos y en los huesos.
Médico: ¿Ha vomitado, le duele la barriga, ha sangrado de las encías?
Paciente: No, nada de eso. Solo un poco de sarpullido en los brazos.
Médico: Tiene 38,6, la presión está bien, el abdomen blando sin dolor. El antígeno NS1 salió positivo y las plaquetas están en 140 mil. Es un dengue sin signos de alarma. Mucho líquido, paracetamol, nada de ibuprofeno, y vuelve mañana para control de hemograma."""),
    ("en", A, ["1F03.0"], """Doctor: So mum, how long has he had the rash?
Mother: Two days. Before that he had fever and cough and his eyes were red for about four days.
Doctor: Has he had his measles injection?
Mother: He missed the nine month one, we moved house.
Doctor: OK. Temperature is 38.9, he has a blotchy red rash starting behind the ears and spreading down, red eyes, runny nose. Chest is clear, no fast breathing, he's drinking, no diarrhoea, ears look fine. This looks like measles without complications. We'll give vitamin A today and tomorrow, paracetamol, and notify public health. Keep him away from the baby and come back if breathing gets fast."""),
    ("zh", S, ["1E32"], """女，28岁。发热2天，最高39.2℃，伴全身肌肉酸痛、头痛、干咳、咽痛。同事多人类似症状。查体：咽充血，双肺呼吸音清。未做流感检测。诊断：流行性感冒（未查病原）。处理：奥司他韦75mg bid×5天，对乙酰氨基酚退热，多饮水休息。"""),
    ("en", T, ["1B51"], """16M, sore throat x2/7 with fever 38.7, painful swallowing, no cough, no coryza. O/E tender anterior cervical nodes, tonsils enlarged with exudate, uvula central, no trismus, no peritonsillar bulge. Centor 4. Rapid strep antigen positive. Dx: streptococcal pharyngitis. Rx: amoxicillin 500mg tds x10/7, ibuprofen PRN. No penicillin allergy."""),
    ("hi-Latn", A, ["1B72.1"], """Doctor: Bachche ko kab se ye daane hain?
Mother: Doctor sahab, paanch din se. Pehle naak ke paas chhota sa daana tha, ab muh ke aas paas phail gaya, peela peela crust ban gaya hai.
Doctor: Bukhar hai? Chhale bade bade paani wale?
Mother: Nahi bukhar nahi hai, bas khujli bahut hai.
Doctor: Honey coloured crusts hain, bulla nahi hai, baaki body clean hai. Ye impetigo hai, non-bullous type. Mupirocin ointment din mein teen baar, crust ko saaf paani se halke se hatana, aur towel alag rakhna."""),

    # ---------------- 02 neoplasms ----------------
    ("en", T, ["2E86.0"], """38F G2P2, c/o heavy periods x1 yr and pelvic pressure. LMP 10 days ago. Hb 10.9. Pelvic USS: bulky uterus with 2 intramural fibroids, largest 5.4 cm, ovaries normal. Pregnancy test neg. Imp: uterine leiomyoma. Plan: tranexamic acid during menses, ferrous sulphate, gyn referral to discuss myomectomy."""),
    ("ar", T, ["2C61.0"], """سيدة 52 سنة، حضرت لمتابعة نتيجة الخزعة. لاحظت كتلة في الثدي الأيسر منذ شهرين. الفحص: كتلة صلبة 2.5 سم في الربع العلوي الخارجي، عقدة إبطية واحدة متحركة. الخزعة الإبرية: سرطان قنوي غازي، درجة 2، مستقبلات الإستروجين إيجابية. التشخيص: سرطان قنوي غازي للثدي. الخطة: إحالة إلى طب الأورام وجراحة الثدي، تصوير مقطعي للتحديد المرحلي. تعاني أيضاً من ارتفاع ضغط الدم على أملوديبين."""),
    ("en", S, ["2C77.0"], """44F referred back after colposcopy. Post-coital bleeding x3/12. Biopsy: invasive squamous cell carcinoma of the cervix. HIV neg. Counselled. Plan: MRI pelvis, oncology referral for staging."""),
    ("ru", T, ["2C82.0"], """Мужчина 68 лет, повторный приём. Жалобы на учащённое ночное мочеиспускание, слабую струю. ПСА 18 нг/мл. Пальцевое ректальное исследование: плотный узел в правой доле. Биопсия простаты: ацинарная аденокарцинома, Глисон 3+4. Сопутствующее: ХОБЛ, курит. Диагноз: аденокарцинома предстательной железы. Направлен к онкоурологу, назначена МРТ малого таза и сцинтиграфия костей."""),
    ("en", A, ["2F30.5"], """Doctor: You said you found a lump in the right breast?
Patient: Yes, about a month ago in the shower. It doesn't hurt. I'm 23.
Doctor: Any discharge from the nipple, any family history of breast cancer?
Patient: No discharge. My aunt had something but I don't know what.
Doctor: I can feel a smooth, rubbery, very mobile lump about two centimetres, no skin changes, no lymph nodes. The ultrasound you brought shows a well-defined oval lesion, BI-RADS 3, typical of a fibroadenoma. We'll repeat the ultrasound in six months, and if it grows we take a biopsy."""),
    ("de", S, ["2F21.0"], """71 J., m. Seit Jahren zunehmende bräunliche, warzige Hautveränderungen am Rücken, jetzt eine juckend. Befund: multiple scharf begrenzte, fettig-verruköse Plaques, "aufgeklebt", Dermatoskopie: Pseudohornzysten, kein Melanomverdacht. Diagnose: seborrhoische Keratosen. Kürettage der juckenden Läsion, sonst keine Therapie nötig."""),
    ("sw", T, ["2C12.02"], """Mwanaume miaka 55, ana historia ya hepatitis B sugu kwa miaka 10, hakuwa anatumia dawa. Analalamika maumivu upande wa kulia juu ya tumbo, kupungua uzito kg 8 kwa miezi 3. Uchunguzi: ini limeongezeka, gumu. AFP 2,400. CT scan: uvimbe wa ini wa sm 7 wenye arterial enhancement na washout. Utambuzi: hepatocellular carcinoma. Mpango: rufaa kwenda oncology KNH, tenofovir ianzishwe."""),

    # ---------------- 03 blood ----------------
    ("en", S, ["3A00.Z"], """29F, fatigue and breathlessness on stairs x2/12. Pale conjunctivae. Hb 8.7, MCV 68, ferritin 6. Periods regular, normal flow; diet mixed. No GI symptoms. Dx: iron deficiency anaemia, cause to be determined. Plan: ferrous sulphate 200mg od, stool for occult blood, repeat FBC 4/52."""),
    ("fr", A, ["3A51.2"], """Médecin : Qu'est-ce qui t'amène aujourd'hui ?
Patient : J'ai très mal dans le dos et dans les jambes depuis hier soir, comme d'habitude quand je fais une crise.
Médecin : Tu es drépanocytaire SS, c'est ça ? De la fièvre, une toux, une douleur thoracique ?
Patient : Non, pas de fièvre, pas de toux. J'ai juste travaillé dehors sous le soleil sans boire.
Médecin : Température 37,2, saturation 97 %, l'auscultation est normale. Hémoglobine à 7,8, comme ta valeur de base. C'est une crise vaso-occlusive douloureuse. On commence l'hydratation et la morphine, et on te garde en observation."""),
    ("en", T, ["3A01.30"], """58F, 3/12 tiredness, tingling in both feet, sore tongue. O/E pallor, smooth beefy tongue, reduced vibration sense at toes. Hb 9.2, MCV 112, B12 90 (low), folate normal. Anti-intrinsic factor antibodies positive. Not vegetarian, no metformin. Dx: pernicious anaemia. Plan: hydroxocobalamin 1mg IM alternate days x2/52 then 3-monthly for life."""),
    ("pt", S, ["3B64.10"], """Mulher, 24 anos, petéquias nas pernas e sangramento gengival há 1 semana. Sem febre, sem esplenomegalia. Hemograma: plaquetas 18.000, Hb e leucócitos normais, esfregaço sem blastos. HIV e hepatite C negativos. Diagnóstico: púrpura trombocitopénica imune primária, recém-diagnosticada. Conduta: prednisolona 1 mg/kg, encaminhamento à hematologia."""),
    ("hi", T, ["3A10.00"], """पुरुष, 19 वर्ष। मलेरिया के इलाज में प्राइमाक्वीन शुरू करने के 3 दिन बाद पेशाब का रंग गहरा (कोला जैसा), आँखों में पीलापन और कमज़ोरी। जाँच: Hb 7.1 (पहले 13.0), रेटिकुलोसाइट 9%, अप्रत्यक्ष बिलीरुबिन बढ़ा हुआ, G6PD स्क्रीनिंग में कमी पाई गई। निदान: G6PD की कमी से हीमोलिटिक एनीमिया। प्राइमाक्वीन बंद, तरल पदार्थ, Hb की निगरानी।"""),
    ("en", A, ["3A51.0"], """Doctor: The results from your blood test are back. You came because you're planning to get married and wanted screening.
Patient: Yes. My fiancé's family asked us both to check.
Doctor: Your haemoglobin electrophoresis shows HbA and HbS, about 38 percent S. That means you carry the sickle cell trait. You don't have the disease, your blood count is normal and you don't need treatment. The important thing is for your partner to be tested, because if he also carries it, each child has a one in four chance of sickle cell disease."""),

    # ---------------- 04 immune ----------------
    ("es", T, ["4A40.00"], """Mujer de 27 años con artralgias en manos y muñecas de 3 meses, eritema malar tras exposición solar, úlceras orales indoloras y caída de pelo. Exploración: sinovitis leve en MCF, eritema en alas de mariposa. Laboratorio: ANA 1/640, anti-DNAdc positivo, C3 bajo, leucopenia 3.200. Orina sin proteinuria, creatinina normal. Diagnóstico: lupus eritematoso sistémico sin afectación renal. Inicio hidroxicloroquina 200 mg/día y fotoprotección. Derivo a reumatología."""),
    ("en", S, ["4A43.20"], """54F, dry eyes and dry mouth x1yr, needs water to swallow bread. No other CTD features. Schirmer 3mm both eyes. Anti-Ro/SSA and anti-La positive, RF positive. Dx: primary Sjögren syndrome. Plan: artificial tears, sugar-free lozenges, rheum referral. Thyroid fine on levothyroxine."""),
    ("en", A, ["4A44.92"], """Doctor: When did the spots on his legs start?
Mother: Three days ago. He had a cold last week, now he complains his tummy hurts and his ankles are swollen.
Doctor: Any blood in the urine or the stool?
Mother: No, I haven't seen any.
Doctor: He's seven, afebrile, there's a palpable purpuric rash over the buttocks and back of the legs, tender swollen ankles, abdomen soft. Platelets are normal, urine dip shows trace blood, no protein, BP normal. This is IgA vasculitis, Henoch-Schönlein purpura. Paracetamol for the pain, and we'll check urine and blood pressure weekly for the next month."""),
    ("tr", T, ["4A85.21"], """22 yaşında kadın, yer fıstıklı tatlı yedikten yaklaşık 20 dakika sonra tüm vücutta kaşıntılı kabarıklıklar ve dudaklarda şişlik gelişmiş. Nefes darlığı, hırıltı, kusma, baş dönmesi yok. TA 118/76, SpO2 %99. Muayene: yaygın ürtiker plakları, dudaklarda anjiyoödem, orofarenks açık. Tanı: gıdaya bağlı ürtiker ve anjiyoödem (yer fıstığı). Setirizin ve prednizolon verildi, 4 saat gözlem, alerji polikliniğine sevk, adrenalin oto-enjektör reçete edildi."""),
    ("de", T, ["4A00.14"], """Patient, 31 J. Rezidivierende, nicht juckende Schwellungen an Händen und Gesicht seit der Jugend, dazu kolikartige Bauchschmerzattacken. Keine Urtikaria. Vater ähnliche Beschwerden. Kein ACE-Hemmer. Labor: C4 erniedrigt, C1-INH-Spiegel und -Funktion vermindert. Diagnose: hereditäres Angioödem bei C1-Inhibitor-Mangel. Notfallausweis, Icatibant für Attacken, Überweisung an Immunologie."""),
    ("en", T, ["4B20.0"], """41F, dry cough and exertional breathlessness x4/12. No fever, no weight loss, non-smoker. O/E tender red nodules on shins, chest clear. CXR: bilateral hilar lymphadenopathy with mild reticular changes. ACE raised, Ca normal. EBUS node biopsy: non-caseating granulomas, AFB and TB culture negative. Dx: pulmonary sarcoidosis. Plan: PFTs, ophthalmology screen, observe, resp follow-up 3/12."""),

    # ---------------- 05 endocrine/metabolic ----------------
    ("en", A, ["5A10"], """Doctor: You've lost a lot of weight, how long has that been going on?
Patient: About a month. I'm always thirsty, I wake up at night to pee, and I'm so tired at school.
Doctor: You're fourteen, your weight is down five kilos since last year. Your random sugar is 21, urine shows ketones plus two, but you're not vomiting and your breathing is normal. Your venous gas is normal, so this isn't DKA. This is new type 1 diabetes. We'll start insulin today and the diabetes educator will teach you and your mum how to inject and check sugars."""),
    ("hi", S, ["5A80.1"], """महिला, 23 वर्ष। अनियमित माहवारी (हर 2-3 महीने), चेहरे पर बाल और मुँहासे, वज़न बढ़ना। BMI 29। अल्ट्रासाउंड: दोनों अंडाशय में 20 से अधिक छोटे फॉलिकल। TSH और प्रोलैक्टिन सामान्य, गर्भ परीक्षण नकारात्मक। निदान: पॉलीसिस्टिक ओवरी सिंड्रोम। सलाह: वज़न घटाना, मेटफॉर्मिन, संयुक्त गर्भनिरोधक गोली।"""),
    ("sw", T, ["5B57.0"], """Mtoto wa kiume miezi 20, mama analeta kwa sababu miguu imepinda na bado hajaanza kutembea vizuri. Ananyonyeshwa tu, hapelekwi juani mara nyingi. Uchunguzi: miguu imepinda nje (bow legs), viganja vya mikono vimevimba, rachitic rosary kifuani. X-ray ya mkono: cupping na fraying ya metaphysis. ALP iko juu, calcium chini kidogo. Utambuzi: rickets (upungufu wa vitamini D). Mpango: vitamini D na calcium, ushauri wa lishe na jua."""),
    ("ar", T, ["5A01.2"], """امرأة 47 سنة، تلاحظ تضخماً في مقدمة الرقبة منذ سنتين يزداد ببطء، دون صعوبة في البلع أو التنفس. لا أعراض فرط أو قصور الغدة. الفحص: غدة درقية متضخمة غير متناظرة بعدة عقد. TSH و T4 الحر طبيعيان. الموجات فوق الصوتية: عدة عقد، أكبرها 1.8 سم، بدون صفات مقلقة. التشخيص: تضخم الغدة الدرقية متعدد العقد غير السام. الخطة: متابعة بالموجات بعد سنة."""),
    ("en", S, ["5C77"], """70M on bendroflumethiazide for HTN, c/o leg cramps and weakness x1/52. No vomiting/diarrhoea. K 2.9, Na 138, Mg normal, Cr normal. ECG: U waves, no arrhythmia. Dx: hypokalaemia, diuretic-related. Plan: stop thiazide, oral KCl, switch to amlodipine, repeat U&E 3/7."""),
    ("ru", T, ["5C72"], """Женщина 79 лет, приведена дочерью: слабость, тошнота, стала путаться последние 3 дня. Принимает индапамид от давления. Неврологически без очаговой симптоматики. Na 124 ммоль/л, K 3,6, глюкоза в норме, креатинин в норме. Клинически эуволемична. Диагноз: гипонатриемия. Индапамид отменён, ограничение жидкости, контроль натрия через 24 часа, направлена в стационар для наблюдения."""),
    ("pt", S, ["5C80.0Z"], """Homem, 45 anos, check-up. Assintomático, não fumador. Pai com enfarte aos 50 anos. Colesterol total 312, LDL 228, HDL 46, triglicéridos 140. Glicemia e TSH normais. Sem xantomas. Diagnóstico: hipercolesterolemia. Conduta: atorvastatina 40 mg, dieta, repetir perfil lipídico em 3 meses."""),

    # ---------------- 06 mental ----------------
    ("en", T, ["6B00"], """34F, teacher, 8/12 of constant worry about work, money and her children's health, can't switch off, poor sleep, muscle tension, irritable. No panic attacks, no low mood or anhedonia, no substance use. TFTs normal. GAD-7 16. Dx: generalised anxiety disorder. Plan: CBT referral, sertraline 50mg od, sleep hygiene, review 4/52."""),
    ("es", A, ["6B01"], """Médico: Cuénteme qué le pasó.
Paciente: Me ha pasado ya cinco o seis veces este mes. De repente el corazón se me acelera, siento que me ahogo, me tiemblan las manos y creo que me voy a morir. Dura unos diez minutos.
Médico: ¿Pasa en algún lugar en particular?
Paciente: No, a veces en casa, a veces en el bus. Ahora tengo miedo de que me vuelva a pasar y casi no salgo.
Médico: El electrocardiograma y la tiroides están normales, no toma café ni otras sustancias. Esto es un trastorno de pánico. Vamos a empezar terapia y un antidepresivo, escitalopram."""),
    ("ar", T, ["6B40"], """رجل 36 سنة، نجا من حادث انفجار في مكان عمله قبل 5 أشهر. يعاني من ذكريات مقتحمة وكوابيس متكررة، يتجنب المرور قرب المصنع، فرط تيقظ ويقفز عند سماع أي صوت عالٍ، نوم متقطع. لا أفكار انتحارية. ينكر تعاطي الكحول. التشخيص: اضطراب الكرب التالي للصدمة. الخطة: إحالة للعلاج النفسي المركّز على الصدمة، سيرترالين 50 ملغ."""),
    ("ru", A, ["6C40.40"], """Врач: Когда вы выпили последний раз?
Пациент: Позавчера вечером. Пил каждый день почти месяц, водку, по бутылке. Решил бросить.
Врач: Что сейчас беспокоит?
Пациент: Руки трясутся, потею, не спал две ночи, сердце колотится. Никого не вижу, ничего не мерещится.
Врач: Пульс 108, давление 150 на 95, температура 37,1, выраженный тремор, сознание ясное, ориентирован, судорог не было. Это синдром отмены алкоголя, неосложнённый. Назначаю диазепам по схеме и тиамин, наблюдение в дневном стационаре."""),
    ("zh", T, ["6A70.1"], """男，42岁。近2个月情绪低落、兴趣减退，早醒，食欲差，体重下降4kg，注意力不集中影响工作，自觉没用。既往无类似发作，无躁狂史。否认幻觉妄想，有消极念头但无自杀计划。PHQ-9 17分。甲状腺功能正常。诊断：抑郁症，单次发作，中度，不伴精神病性症状。处理：舍曲林50mg qd，心理治疗转介，2周复诊。"""),
    ("en", A, ["6A05.2"], """Doctor: What are the teachers saying about him?
Father: That he can't sit still, he's always out of his seat, he interrupts, and he never finishes his work. It's been like that since nursery.
Doctor: And at home?
Father: Same. He loses everything, forgets what we tell him, runs everywhere, climbs on things.
Doctor: He's eight. Both your forms and the teacher's forms score high on inattention and on hyperactivity-impulsivity, in both settings, for more than six months. His hearing and vision checks were normal. This fits ADHD, combined presentation. We'll start with parent training and school support and discuss medication at the next visit."""),
    ("en", S, ["6A20.10"], """29M, known schizophrenia, 3rd relapse, stopped olanzapine 2/12 ago. Brought by brother: hearing voices again, believes neighbours poisoning food, not sleeping. No violence, no SI. No drug use per brother. Dx: schizophrenia, multiple episodes, currently symptomatic. Plan: restart olanzapine 10mg, consider depot, CMHT follow-up."""),
    ("fr", T, ["6A71.1"], """Femme 48 ans, suivie pour dépression récurrente (2 épisodes antérieurs, 2015 et 2020). Depuis 6 semaines : tristesse, perte d'intérêt, insomnie, fatigue, culpabilité, difficultés de concentration ; continue de travailler avec difficulté. Pas d'idées suicidaires, pas de symptômes psychotiques. Diagnostic : trouble dépressif récurrent, épisode actuel modéré, sans symptômes psychotiques. Reprise de l'escitalopram 10 mg, psychothérapie."""),

    # ---------------- 07 sleep ----------------
    ("fr", S, ["7A00"], """Homme 55 ans. Difficultés d'endormissement et réveils nocturnes presque toutes les nuits depuis 8 mois, fatigue et irritabilité dans la journée. Pas de ronflement rapporté, pas de jambes sans repos. Humeur correcte. Diagnostic : insomnie chronique. Thérapie cognitive et comportementale de l'insomnie, éviter écrans et café le soir."""),
    ("en", A, ["7A01"], """Doctor: How long have you had trouble sleeping?
Patient: About three weeks, since my father passed away. I lie awake for hours and wake at four.
Doctor: Before that, did you sleep well?
Patient: Yes, always.
Doctor: And during the day, are you managing at work? Any thoughts of harming yourself?
Patient: Tired but managing. No, nothing like that.
Doctor: This is short-term insomnia related to grief. We'll go over sleep habits, and I'll give you a few nights of zopiclone only as a backup. Come back if it lasts beyond three months or your mood drops."""),
    ("en", T, ["7A41"], """52M, BMI 36, wife reports loud snoring and witnessed apnoeas, excessive daytime sleepiness, nearly fell asleep driving. ESS 15. Neck 45cm. HTN on amlodipine. Home sleep study: AHI 34/h, nadir SpO2 78%. Dx: obstructive sleep apnoea. Plan: CPAP titration, weight loss, advise not to drive until treated."""),
    ("de", T, ["7A80"], """Patientin, 63 J., klagt über ein unangenehmes Kribbeln und Ziehen in beiden Beinen abends in Ruhe, mit unwiderstehlichem Bewegungsdrang, Besserung beim Umhergehen. Einschlafstörung seit einem Jahr. Neurologischer Befund unauffällig, keine Polyneuropathie. Ferritin 28 µg/l, Nierenwerte normal. Diagnose: Restless-Legs-Syndrom. Eisensubstitution, Schlafhygiene, ggf. Pramipexol."""),
    ("en", S, ["7A20.0"], """19F student, 2yr excessive daytime sleepiness with sudden knee buckling when laughing. Sleep paralysis occasionally. MSLT: mean latency 4 min, 3 SOREMPs. CSF hypocretin low. Dx: narcolepsy type 1. Plan: modafinil, scheduled naps, driving advice."""),
    ("es", S, ["7B00.1"], """Niño de 8 años. Los padres lo encuentran caminando por la casa dormido, 2-3 veces al mes, en las primeras horas de la noche, sin recordarlo por la mañana. No movimientos tónico-clónicos, no incontinencia. Desarrollo y exploración normales. Diagnóstico: sonambulismo. Medidas de seguridad en casa, horario de sueño regular. Control en 3 meses."""),
    ("en", S, ["7A60"], """17M, can't fall asleep before 3am for over a year, then can't wake for school, late most mornings. On holidays sleeps 3am-11am and feels fine. Sleep diary x2/52 confirms consistent late but normal-length sleep. No low mood, no snoring, gaming until late. Dx: delayed sleep-wake phase disorder. Plan: fixed wake time, morning light, low-dose melatonin early evening, screens off 1h before bed."""),

    # ---------------- 08 nervous ----------------
    ("pt", T, ["8A80.0"], """Mulher, 31 anos, cefaleias recorrentes desde a adolescência, 3-4 crises/mês, unilaterais, pulsáteis, com náuseas, fotofobia e fonofobia, duram cerca de 12 horas, pioram com esforço. Sem alterações visuais ou sensitivas antes das crises. Exame neurológico normal. Diagnóstico: enxaqueca sem aura. Conduta: sumatriptano na crise, diário de cefaleias, propranolol profilático."""),
    ("sw", A, ["8B88.0"], """Daktari: Shida ilianza lini?
Mgonjwa: Jana asubuhi niliamka uso wangu umepinda upande wa kulia, maji yanatoka mdomoni nikinywa chai.
Daktari: Ulikuwa na maumivu nyuma ya sikio?
Mgonjwa: Ndio kidogo juzi.
Daktari: Huwezi kufunga jicho la kulia vizuri, huwezi kukunja paji la uso upande huo. Mikono na miguu ina nguvu sawa, hakuna vipele sikioni. Hii ni Bell's palsy. Nitakupa prednisolone kwa siku kumi na matone ya macho, na ufunge jicho usiku."""),
    ("en", S, ["8C10.0"], """46F, typist, tingling thumb/index/middle fingers R hand x3/12, wakes her at night, shakes hand for relief. Tinel +, Phalen + R. No thenar wasting. TSH normal, not pregnant. Dx: carpal tunnel syndrome R. Plan: night splint, NCS referral."""),
    ("hi-Latn", A, ["8A63.00"], """Doctor: Fit kitni der tak aaya tha?
Mother: Doctor ji, ek do minute hi. Pura body akad gaya, aankhen upar chali gayi, phir apne aap ruk gaya.
Doctor: Bukhar kab se hai?
Mother: Aaj subah se, 102 tha. Pehle kabhi aisa nahi hua.
Doctor: Baby 18 mahine ka hai, abhi fully conscious hai, khel raha hai, neck stiff nahi hai, fontanelle normal. Ek hi baar aaya, 24 ghante mein dobara nahi. Kaan laal hai, viral fever lag raha hai. Ye simple febrile seizure hai. Paracetamol dijiye, aur agar 5 minute se zyada fit ho toh turant emergency aayiye."""),
    ("tr", S, ["8B82.0"], """58 yaşında kadın. Sağ yanakta ve çenede saniyeler süren, elektrik çarpması gibi bıçak saplanır tarzda ağrı atakları, 3 aydır; diş fırçalarken ve yemek yerken tetikleniyor. Nörolojik muayene normal, duyu kaybı yok. MR'da nörovasküler temas dışında patoloji yok. Tanı: klasik trigeminal nevralji. Karbamazepin 100 mg 2x1 başlandı."""),
    ("en", A, ["8A81.1"], """Doctor: Tell me about the headaches.
Patient: Maybe twice a week, both sides, like a tight band around my head. Usually by the afternoon at the office.
Doctor: Any vomiting, flashing lights, does light bother you?
Patient: No vomiting, no flashing. I can still work through it.
Doctor: Your blood pressure is 122 over 78, neurological exam is normal, eyes look fine. These are frequent episodic tension-type headaches. Let's limit painkillers to two days a week, work on posture and screen breaks, and if they keep coming we can try amitriptyline."""),
    ("en", T, ["8A00.0Z"], """72M, wife noticed slow walking and tremor R hand at rest x1yr, smaller handwriting. O/E pill-rolling rest tremor R, cogwheel rigidity R wrist, bradykinesia, reduced arm swing R, no postural instability. No antipsychotics. Dx: Parkinson disease. Plan: levodopa/carbidopa, physio, neuro referral."""),

    # ---------------- 09 eye ----------------
    ("en", S, ["9A60.02"], """24F, itchy watery eyes both sides x1/52 with sneezing, every year this season. O/E bilateral conjunctival injection, papillae, no discharge, cornea clear, VA 6/6. Dx: seasonal allergic conjunctivitis. Rx: olopatadine drops bd, cold compresses."""),
    ("es", A, ["9A01.20"], """Médico: ¿Qué le pasó en el ojo?
Paciente: Desde hace dos días tengo un granito en el borde del párpado de abajo, me duele mucho al tocarlo.
Médico: ¿Ve bien? ¿Tiene fiebre o se le hinchó toda la cara?
Paciente: Veo bien, no tengo fiebre.
Médico: Hay un nódulo rojo, doloroso, con punta amarilla en la base de una pestaña del párpado inferior derecho, por fuera. La conjuntiva y la córnea están bien, no hay celulitis. Es un orzuelo externo. Compresas tibias cuatro veces al día, no lo apriete, y pomada antibiótica si se abre."""),
    ("en", T, ["9A02.0Z"], """35M, painless lump L upper eyelid x6/52, started as small swelling, no discharge. O/E firm non-tender 6mm nodule within tarsal plate, overlying skin normal, conjunctiva normal, VA 6/6 both. No previous lesions at this site. Imp: chalazion. Plan: warm compresses and lid massage x4/52, I&C if persistent."""),
    ("hi", T, ["9B10.02"], """पुरुष, 69 वर्ष, बाईं आँख से धीरे-धीरे दिखना कम होना 1 साल से, अब केवल उंगलियाँ गिन पाते हैं। दर्द या लालिमा नहीं। जाँच: बाईं आँख में सफ़ेद, पूरी तरह अपारदर्शी लेंस, फंडस दिखाई नहीं देता, आँख का दबाव 15। दाहिनी आँख में प्रारंभिक मोतियाबिंद। निदान: बाईं आँख का परिपक्व आयु-संबंधी मोतियाबिंद। योजना: मोतियाबिंद ऑपरेशन (फेको + IOL)। मधुमेह नहीं, बीपी की दवा लेते हैं।"""),
    ("fr", S, ["9C61.02"], """Homme 64 ans, adressé par l'opticien. Asymptomatique. PIO 26 mmHg OD et 25 OG, angle ouvert à la gonioscopie, excavation papillaire 0,7, champ visuel : scotome arciforme débutant OD. Diagnostic : glaucome primitif à angle ouvert. Latanoprost 1 goutte le soir dans les deux yeux, contrôle dans 6 semaines."""),
    ("sw", S, ["9A61.1"], """Mwanaume miaka 45, mvuvi wa Ziwa Victoria. Analalamika jicho la kulia kuwa jekundu na kuhisi kama kuna mchanga kwa miezi mingi. Uchunguzi: nyama ya pembetatu kutoka upande wa pua inaingia kwenye cornea mm 2, haifiki pupil. Kuona 6/9. Utambuzi: pterygium. Mpango: miwani ya jua, lubricant drops, rufaa kwa upasuaji ikiongezeka."""),
    ("zh", A, ["9D00.0"], """医生：孩子哪里不舒服？
家长：老师说他看黑板看不清，总是眯眼，回家看电视也凑得很近。
医生：多大了？平时每天用手机多久？
家长：10岁，作业加平板每天三四个小时。
医生：视力右眼0.4，左眼0.5，睫状肌麻痹验光双眼都是负两百度左右，没有散光，眼底正常。这是近视。给他配眼镜，每天户外活动两小时，半年复查。"""),
    ("en", T, ["9B71.1"], """58M, poorly controlled hypertension, BP today 186/110, no headache or visual loss. Fundoscopy: AV nipping, cotton wool spots and flame haemorrhages both eyes, no papilloedema. Not diabetic, HbA1c 5.4. Imp: hypertensive retinopathy. Plan: optimise antihypertensives (add amlodipine to losartan), urgent ophthalmology review, renal function."""),

    # ---------------- 10 ear ----------------
    ("en", A, ["AB00"], """Doctor: How long has she been pulling at her ear?
Mother: Since last night, she cried all night and had a fever of 38.8.
Doctor: Any discharge from the ear?
Mother: No.
Doctor: She's two. The left eardrum is red and bulging, right one is normal, there's no discharge, throat is a bit red, chest clear. This is acute otitis media on the left. Amoxicillin for five days and paracetamol, and come back if she's not better in two to three days."""),
    ("ar", S, ["AA03"], """رجل 33 سنة، حكة وانسداد في الأذن اليمنى منذ أسبوعين بعد السباحة، يستخدم أعواد القطن. الفحص: كتل بيضاء رمادية مع نقاط سوداء في قناة الأذن الخارجية، طبلة الأذن سليمة. التشخيص: فطار الأذن. الخطة: تنظيف القناة، قطرة كلوتريمازول، تجنب دخول الماء."""),
    ("en", S, ["AA42"], """67F, R ear blocked and muffled hearing x2/52. No pain, discharge or vertigo. O/E R canal fully occluded by hard wax, L ear normal. Dx: impacted cerumen R. Plan: olive oil drops x1/52 then irrigation."""),
    ("de", A, ["AB31.2"], """Arzt: Wann tritt der Schwindel auf?
Patientin: Morgens beim Umdrehen im Bett nach rechts, dann dreht sich alles für ein paar Sekunden. Auch wenn ich nach oben ins Regal schaue.
Arzt: Hören Sie schlechter, haben Sie Ohrgeräusche oder Kopfschmerzen?
Patientin: Nein, nichts davon.
Arzt: Der Dix-Hallpike-Test rechts löst einen kurzen geotropen torsionalen Nystagmus aus, links negativ, sonst neurologisch unauffällig. Das ist ein gutartiger Lagerungsschwindel des rechten hinteren Bogengangs. Ich mache jetzt ein Epley-Manöver und zeige Ihnen die Übungen für zu Hause."""),
    ("sw-en", A, ["AA91.0"], """Daktari: Hii sikio imekuwa ikitoa maji kwa muda gani?
Mgonjwa: Daktari, ni kama two years sasa, inatoka, inakauka, alafu inarudi tena. Haina harufu mbaya sana, haiumi.
Daktari: Unasikia vizuri upande huo?
Mgonjwa: Si poa, kidogo kidogo tu.
Daktari: Kuna discharge ya mucoid, eardrum ina central perforation kubwa, hakuna cholesteatoma, hakuna granulation. Hii ni chronic suppurative otitis media, tubotympanic type. Tutasafisha, utatumia ciprofloxacin ear drops, usiingize maji, na nikupe referral ya ENT kwa audiogram na repair."""),
    ("en", T, ["AB54"], """76M, gradual hearing loss both ears over years, struggles in noisy rooms, TV loud per wife. No tinnitus, vertigo, otalgia or discharge. No noise exposure history. Otoscopy normal both. Audiogram: bilateral symmetrical high-frequency sensorineural loss. Dx: presbycusis. Plan: hearing aid fitting referral. Known BPH on tamsulosin."""),
    ("pt", S, ["AA3Z"], """Mulher, 26 anos, dor no ouvido esquerdo há 3 dias após praia, dor ao tocar no trago. Otoscopia: canal edemaciado e eritematoso com algum detrito, membrana timpânica íntegra. Sem febre. Diagnóstico: otite externa. Conduta: gotas de ciprofloxacina com hidrocortisona, manter o ouvido seco."""),

    # ---------------- 11 circulatory ----------------
    ("fr", T, ["BD74.10"], """Femme 52 ans, aide-soignante, jambes lourdes et veines dilatées à la jambe droite depuis plusieurs années, pire en fin de journée. Pas d'ulcère, pas d'œdème important. Examen : varices tronculaires sur le trajet de la grande veine saphène droite. Écho-Doppler : reflux saphène interne à la jonction saphéno-fémorale, pas de thrombose. Diagnostic : varices des membres inférieurs avec reflux de la grande saphène. Bas de contention, orientation vers chirurgie vasculaire."""),
    ("en", T, ["BA41.1"], """63M, 2h of central chest tightness at rest, radiating to L arm, sweaty. Smoker, T2DM. BP 148/90, HR 96. ECG: ST depression V4-V6, no ST elevation. Troponin I elevated on POC. Imp: NSTEMI. Plan: aspirin 300mg, clopidogrel, GTN, ambulance transfer to cardiology. Differential aortic dissection unlikely - equal pulses, no tearing pain."""),
    ("sw", T, ["BA01"], """Mama wa miaka 60, ana shinikizo la damu kwa miaka 12, hanywi dawa kila siku. Analalamika kupumua kwa shida akipanda mlima na kuchoka. BP 172/104. Hana uvimbe miguuni, mapafu safi. ECG: left ventricular hypertrophy. Echo: LV hypertrophy, EF 58%, hakuna tatizo la valve. Utambuzi: hypertensive heart disease. Mpango: amlodipine na losartan, kupunguza chumvi, kurudi baada ya mwezi mmoja."""),
    ("hi", T, ["BB60.0"], """महिला, 32 वर्ष, बचपन में बार-बार गले में खराश और जोड़ों में दर्द का इतिहास। 6 महीने से सीढ़ियाँ चढ़ने पर साँस फूलना, धड़कन। जाँच: मिड-डायस्टोलिक मर्मर एपेक्स पर, ECG में साइनस रिदम। इको: माइट्रल वाल्व मोटा, फिश-माउथ, वाल्व क्षेत्र 1.2 cm², अन्य वाल्व सामान्य। निदान: रूमेटिक माइट्रल स्टेनोसिस। योजना: बेंज़ाथीन पेनिसिलिन हर 3 हफ़्ते, मूत्रवर्धक, कार्डियोलॉजी रेफ़रल।"""),
    ("en", A, ["BC81.30"], """Doctor: How often do the palpitations come?
Patient: Every couple of weeks. My heart suddenly races and feels irregular, lasts a few hours and then stops by itself.
Doctor: Any chest pain or fainting?
Patient: No.
Doctor: Your ECG today is normal sinus rhythm, but the Holter caught a six-hour run of atrial fibrillation that ended on its own. Thyroid is normal, the echo is fine. So this is paroxysmal atrial fibrillation. Your CHA2DS2-VASc is two with your age and high blood pressure, so I'm recommending an anticoagulant, and bisoprolol for rate control."""),
    ("es", S, ["BB20.Z"], """Varón 26 años, dolor torácico punzante hace 3 días, empeora al acostarse y mejora inclinado hacia delante, tras cuadro gripal. Roce pericárdico. ECG: elevación difusa del ST con descenso del PR. Troponina normal. Eco: derrame mínimo, sin taponamiento. Diagnóstico: pericarditis aguda. Ibuprofeno 600 mg/8h y colchicina 3 meses."""),
    ("ru", S, ["BD40.0"], """Мужчина 66 лет, курильщик 40 лет. Боль в левой икре при ходьбе через 200 м, проходит в покое за 2-3 минуты. Пульс на тыльной артерии стопы слева ослаблен, ЛПИ 0,62 слева. Трофических язв нет. Диагноз: атеросклероз артерий нижних конечностей, перемежающаяся хромота. Отказ от курения, аспирин, статин, дозированная ходьба, консультация сосудистого хирурга."""),
    ("en", S, ["BA50"], """69M, routine cardiology f/u, MI 2 years ago (stented LAD), no angina since, walks 3km daily. BP 128/76. ECG old Q waves V1-V3. On aspirin, atorvastatin, bisoprolol, ramipril. Dx: old myocardial infarction. Continue meds, lipids at target."""),

    # ---------------- 12 respiratory ----------------
    ("en", T, ["CA08.02"], """31M, perennial blocked nose and sneezing worse in mornings and when cleaning, year-round, no seasonal pattern. No wheeze. O/E pale boggy turbinates, no polyps. Skin prick: house dust mite strongly positive, pollens and cat negative. Dx: allergic rhinitis due to house dust mite. Rx: fluticasone nasal spray, mattress covers, loratadine PRN."""),
    ("pt", A, ["CA41.0"], """Médico: Desde quando o bebé está com tosse?
Mãe: Há três dias começou com nariz entupido, ontem começou a tossir muito e hoje respira depressa.
Médico: Está a mamar bem?
Mãe: Mama menos, mas mama.
Médico: Tem cinco meses, sem febre, frequência respiratória 52, alguma retração subcostal ligeira, sibilos e crepitações finas nos dois campos, saturação 95 %. O teste rápido de VSR deu positivo. É uma bronquiolite por vírus sincicial respiratório. Não precisa de antibiótico. Lavagem nasal, mamadas pequenas e frequentes, e volte já se ficar cansado ou a saturação baixar."""),
    ("en", A, ["CA23.02"], """Doctor: How has the wheezing been?
Patient: Mostly fine, I use the blue inhaler maybe once a week, usually when I'm around my sister's cat.
Doctor: Any night waking, any attacks needing steroids or hospital?
Patient: No, nothing like that.
Doctor: You've had eczema and hay fever since childhood, your IgE is up and the skin test is positive for cat and dust mite. Your peak flow is 92 percent of predicted and your chest is clear today. So this is allergic asthma, well controlled, no current exacerbation. We'll switch you to a low-dose budesonide-formoterol as needed and talk about allergen avoidance."""),
    ("zh", T, ["CA23.22"], """女，35岁。反复干咳4个月，夜间及凌晨加重，遇冷空气或闻到油烟时诱发，无喘息、无发热，无反流症状，未服用ACEI。胸片正常。肺功能：通气功能正常，支气管激发试验阳性，FeNO 48 ppb。诊断：咳嗽变异性哮喘。处理：布地奈德/福莫特罗吸入，4周后复诊。"""),
    ("en", T, ["CB21.1"], """21M, tall and thin, smoker, sudden R-sided pleuritic chest pain and breathlessness at rest 6h ago, no trauma. RR 22, SpO2 95% RA, HR 98, BP normal. Reduced breath sounds R, hyper-resonant. CXR: R apical pneumothorax 2.5cm at hilum, no mediastinal shift, no underlying lung disease. Dx: primary spontaneous pneumothorax. Plan: transfer to ED for aspiration."""),
    ("ar", S, ["CA0A.Z"], """رجل 44 سنة، انسداد الأنف وإفرازات أنفية خلفية سميكة وضعف حاسة الشم منذ 5 أشهر، ألم ضاغط في الوجه. لم يتحسن مع المضادات الحيوية. منظار الأنف: وذمة الغشاء المخاطي وإفرازات قيحية في الصماخ الأوسط، لا سلائل. التشخيص: التهاب الجيوب الأنفية المزمن. الخطة: غسول ملحي، بخاخ كورتيزون أنفي، تصوير مقطعي للجيوب."""),
    ("tr", S, ["CA0J.Z"], """45 yaşında erkek. Bir yıldır iki taraflı burun tıkanıklığı, koku alamama. Astım yok, aspirin duyarlılığı yok. Endoskopi: her iki orta meatusta gri, soluk, polipoid kitleler. Tanı: nazal polip. Mometazon sprey, KBB'de BT ve cerrahi değerlendirme."""),

    # ---------------- 13 digestive ----------------
    ("en", T, ["DB10.02"], """19M, periumbilical pain x18h now localised to RIF, anorexia, vomited once. T 37.9, HR 100. Tender RIF with rebound at McBurney's, Rovsing +, no generalised guarding, abdomen otherwise soft. WCC 14. UA clear. USS: non-compressible appendix 9mm, no free fluid or collection. Dx: acute appendicitis, no peritonitis. Plan: NPO, IV fluids, surgical referral."""),
    ("en", A, ["DD91.01"], """Doctor: How long has this been going on?
Patient: About a year. I get cramping in my lower tummy, then I have to run to the toilet, loose stools three or four times a day. It's better after I go.
Doctor: Any blood, weight loss, waking at night with it?
Patient: No blood, my weight is the same, it never wakes me.
Doctor: You're 27, your blood count, coeliac screen and calprotectin are normal, stool tests are negative. This is irritable bowel syndrome, diarrhoea-predominant. We'll try a low FODMAP diet with the dietician and loperamide when you need it."""),
    ("sw", T, ["DD51"], """Mwanaume miaka 50, mbeba mizigo sokoni, analalamika uvimbe kwenye kinena upande wa kulia kwa miezi 4, unaongezeka akikohoa au kubeba mizigo, unarudi ndani akilala. Hakuna maumivu makali, hakutapika. Uchunguzi: uvimbe unaorudishwa ndani, cough impulse ipo, haufiki scrotum. Utambuzi: inguinal hernia. Mpango: rufaa kwa upasuaji wa hernia, epuka kubeba mizigo mizito."""),
    ("ar", T, ["DA63.1"], """رجل 38 سنة، ألم حارق في أعلى البطن منذ شهرين، يتحسن بعد الأكل ويوقظه ليلاً. لا قيء دموي، لا براز أسود، لا يتناول مسكنات. التنظير: قرحة في البصلة الاثني عشرية 8 ملم دون نزف نشط. اختبار اليوريا السريع إيجابي للملوية البوابية. التشخيص: قرحة الاثني عشر المرتبطة بالملوية البوابية. العلاج الثلاثي لمدة 14 يوماً ثم أوميبرازول."""),
    ("en", S, ["DA01.10"], """22F, recurrent painful mouth ulcers since teens, 2-3 episodes a year, heal in 10 days. O/E three 4mm round ulcers with yellow base and red halo on buccal mucosa. No genital ulcers, no eye or joint symptoms, no GI symptoms. Dx: minor recurrent aphthous ulcers. Rx: triamcinolone in orabase, chlorhexidine mouthwash."""),
    ("zh", T, ["DB92.0"], """男，45岁，体检发现转氨酶轻度升高（ALT 78）。不饮酒，BMI 30，腹型肥胖，空腹血糖6.4。乙肝、丙肝阴性，无肝毒性药物。B超：肝实质回声增强，弥漫性脂肪肝。FIB-4 0.9。诊断：非酒精性脂肪肝（单纯性脂肪变）。处理：减重7-10%，饮食运动，3-6月复查肝功。"""),
    ("en", T, ["DA0B.6"], """23M, pain and swelling behind lower L last molar x3/7, bad taste, difficulty opening mouth fully. T 37.6. O/E partially erupted lower L third molar with swollen, red, tender operculum, pus on pressure, mild trismus, no facial swelling spreading to neck. Dx: pericoronitis. Rx: chlorhexidine rinses, metronidazole 400mg tds x5/7, dental referral."""),

    # ---------------- 14 skin ----------------
    ("en", S, ["EA90.0"], """40M, itchy scaly patches on elbows, knees and lower back x2yrs. O/E well-demarcated erythematous plaques with silvery scale, nail pitting. No joint pain. Dx: chronic plaque psoriasis. Rx: calcipotriol/betamethasone gel, emollients. Drinks 4 beers/day - counselled."""),
    ("sw-en", A, ["EA80.0"], """Daktari: Mtoto ako na miezi ngapi?
Mama: Ana six months, daktari. Ngozi yake iko dry sana, mashavu ni mekundu, anakwaruza usiku mzima hata analia.
Daktari: Kuna mtu kwa familia ako na asthma ama allergy?
Mama: Baba yake ako na asthma.
Daktari: Kuna red, dry, scaly patches kwa cheeks na extensor ya mikono, hakuna pus, diaper area iko clear. Hii ni infantile atopic eczema. Utumie emollient mara nyingi kwa siku, osha na sabuni isiyo na perfume, na hydrocortisone 1% kwa siku saba kwa zile red patches."""),
    ("en", S, ["EA81.1"], """33M, itchy flaky scalp x3/12, worse with stress. O/E greasy yellowish scale with mild erythema over scalp and behind ears, face clear. No hair loss. Dx: seborrhoeic dermatitis of scalp. Rx: ketoconazole 2% shampoo twice weekly."""),
    ("hi", T, ["ED63.0"], """पुरुष, 26 वर्ष, हाथों और होंठों के आसपास सफ़ेद दाग़ 8 महीने से, धीरे-धीरे बढ़ रहे हैं। खुजली या सुन्नपन नहीं। जाँच: दोनों हाथों की उँगलियों और मुँह के चारों ओर दूधिया-सफ़ेद, स्पष्ट किनारों वाले धब्बे, वुड लैंप में चमकीले, संवेदना सामान्य। थायरॉइड सामान्य। निदान: विटिलिगो (सफ़ेद दाग़)। उपचार: टैक्रोलिमस मरहम, फोटोथेरेपी पर विचार।"""),
    ("es", A, ["ED70.20"], """Médico: ¿Desde cuándo se le cae el pelo así?
Paciente: Hace un mes mi peluquera vio una zona sin pelo detrás de la cabeza, ahora hay otra más pequeña.
Médico: ¿Le pica, le duele, se ha puesto tintes?
Paciente: No, nada.
Médico: Tiene dos placas redondas, lisas, sin descamación ni cicatriz, con pelos en signo de exclamación en el borde. El resto del cuero cabelludo está bien y las uñas normales. Es una alopecia areata en placas. Le pongo un corticoide tópico potente y, si no responde, infiltraciones."""),
    ("fr", T, ["EE60.00"], """Femme 22 ans, masse ferme sur le lobe de l'oreille gauche apparue progressivement 6 mois après un piercing, prurigineuse, augmentant de taille. Examen : nodule fibreux de 1,5 cm, lisse, brillant, dépassant les limites de la cicatrice initiale. Pas d'infection. Diagnostic : chéloïde du lobe de l'oreille. Infiltrations de triamcinolone toutes les 4 semaines, discussion d'une exérèse."""),
    ("en", T, ["EB00.1"], """36F, near-daily itchy wheals lasting <24h for 4 months, no clear trigger, no angioedema of throat. No new meds, no NSAIDs. O/E scattered wheals on trunk. FBC, TSH, CRP normal. Dx: chronic spontaneous urticaria. Rx: cetirizine 10mg, up-dose to 20mg bd if needed, review 4/52."""),

    # ---------------- 15 musculoskeletal ----------------
    ("es", T, ["FA20.0"], """Mujer de 49 años con dolor e hinchazón de articulaciones pequeñas de manos y pies desde hace 4 meses, rigidez matutina de 2 horas. Exploración: sinovitis en MCF 2-3 y IFP bilateral, compresión metatarsal dolorosa. FR 120 UI/ml y anti-CCP positivos, VSG 48. Rx manos: osteopenia yuxtaarticular sin erosiones. Diagnóstico: artritis reumatoide seropositiva. Inicio metotrexato 15 mg semanal con ácido fólico, derivo a reumatología. Hipotiroidismo en tratamiento."""),
    ("sw", A, ["FA25.0"], """Daktari: Kidole gumba cha mguu kilianza kuuma lini?
Mgonjwa: Jana usiku baada ya sherehe, nilikula nyama ya mbuzi na kunywa pombe. Siwezi hata kuvaa kiatu, hata shuka likigusa linauma.
Daktari: Umewahi kupata hivi kabla?
Mgonjwa: Mara moja mwaka jana, iliisha yenyewe.
Daktari: Kidole kikubwa cha mguu wa kulia kimevimba, chekundu na moto. Hakuna jeraha, homa haipo. Uric acid ni 9.8. Hunywi diuretics, figo ziko sawa. Hii ni gout ya kawaida (primary). Nakupa colchicine na diclofenac, na baadaye tutaanzisha allopurinol."""),
    ("en", S, ["FB40.5"], """32F, 3/12 post-partum, pain radial side R wrist lifting baby. Tender over first dorsal compartment, Finkelstein +. No numbness. Dx: de Quervain tenosynovitis. Plan: thumb spica splint, ice, topical NSAID, steroid injection if persists."""),
    ("en", S, ["FB40.4"], """58F, T2DM, R ring finger catches and locks in flexion in the mornings x2/12, has to straighten it with other hand. Tender nodule over A1 pulley. Dx: trigger finger R ring. Plan: steroid injection today."""),
    ("zh", S, ["FB83.11"], """女，67岁，绝经17年。体检骨密度：腰椎T值-3.0，股骨颈-2.6。无骨折史，无激素使用史，钙、维生素D、甲功正常。诊断：绝经后骨质疏松症。处理：阿仑膦酸钠70mg每周一次，钙剂+维生素D，防跌倒。"""),
    ("en", T, ["FA80.9", "FA80.B"], """44M, warehouse worker, low back pain radiating down back of L leg to lateral foot x3/52 after lifting. Worse sitting and coughing. No saddle anaesthesia, bladder and bowel normal. SLR positive L at 40 deg, reduced L ankle jerk, mild weakness of L plantarflexion. MRI: L5/S1 disc degeneration with posterolateral disc prolapse compressing L S1 root. Dx: lumbar disc prolapse with S1 radiculopathy. Plan: analgesia, physio, spinal referral."""),
    ("en", A, ["FA92.0Z"], """Doctor: Tell me about the back pain.
Patient: It's been about three years. It's worst in the morning, I'm stiff for over an hour, and it gets better when I exercise, not when I rest. Sometimes it wakes me in the early hours.
Doctor: Any eye problems, psoriasis, bowel trouble?
Patient: I had a red painful eye once last year.
Doctor: You're 29. Lumbar flexion is reduced, Schober is 2 centimetres, sacroiliac joints are tender. HLA-B27 is positive and the MRI shows bilateral sacroiliitis. This is axial spondyloarthritis. We'll start naproxen, physiotherapy, and refer you to rheumatology."""),

    # ---------------- 16 genitourinary ----------------
    ("en", A, ["GB70.1"], """Doctor: Where's the pain?
Patient: Left side, it comes in waves, goes down towards my groin. It started at 3am. I couldn't keep still.
Doctor: Any fever, burning when you pass urine?
Patient: No fever. Urine looked pinkish.
Doctor: You're 38, temperature normal, left loin tender, abdomen otherwise soft. Urine dip shows blood, no nitrites or leukocytes. CT KUB shows a 5 millimetre stone in the left distal ureter with mild hydronephrosis. Kidney function is normal. This is a ureteric stone. Diclofenac, tamsulosin to help it pass, plenty of fluids, and strain your urine."""),
    ("en", T, ["GB61.3"], """66F, T2DM 20yrs, HTN, routine review. Asymptomatic. eGFR 38 and 36 three months apart, ACR 8 mg/mmol. BP 142/86. No oedema. USS: normal-sized kidneys. Dx: CKD stage G3b. Plan: start dapagliflozin, optimise ramipril, avoid NSAIDs, renal dosing of metformin, recheck U&E 3/12."""),
    ("sw", S, ["GA20.50"], """Mwanamke miaka 41, hedhi nzito sana kwa miezi 8, anabadilisha pedi kila saa moja siku za kwanza, damu ina mabonge, inachukua siku 7. Mzunguko ni wa kawaida siku 28. Hb 10.2. Ultrasound: mfuko wa uzazi ni wa kawaida, hakuna fibroids. Pregnancy test negative. Utambuzi: heavy menstrual bleeding. Mpango: tranexamic acid, chuma, kufikiria IUS ya levonorgestrel."""),
    ("es", T, ["GA18.0"], """Mujer de 26 años, dolor leve en fosa ilíaca derecha intermitente desde hace 2 semanas, ciclos regulares, FUR hace 20 días. Test de embarazo negativo. Exploración: abdomen blando, dolor leve a la palpación profunda en FID, sin signos peritoneales. Ecografía transvaginal: quiste simple, anecoico, de pared fina, de 4 cm en ovario derecho, sin flujo sospechoso. Diagnóstico: quiste folicular de ovario. Analgesia y ecografía de control tras la próxima menstruación."""),
    ("hi-Latn", S, ["GB00.Z"], """45M, scrotum mein right side swelling 6 mahine se, painless, dheere dheere badh raha hai. O/E soft, fluctuant, transilluminates, testis alag se feel nahi ho raha, upar se get above possible. USS: simple hydrocele, testis normal. Dx: hydrocele. Plan: surgery ke liye refer, abhi supportive underwear."""),
    ("en", S, ["GB02.1"], """28M, 3/7 painful swollen L scrotum, dysuria, new partner. T 38.1. Tender swollen L epididymis, Prehn +, cremasteric reflex present. Doppler: increased epididymal flow, no abscess, no torsion. Dx: epididymo-orchitis, no abscess. Rx: ceftriaxone 500mg IM + doxycycline 100mg bd x10/7, partner notification."""),
    ("pt", T, ["GA07.0", "GA05.0"], """Mulher, 23 anos, dor pélvica bilateral há 4 dias, corrimento vaginal amarelado, febre 38,3 °C. Teste de gravidez negativo. Exame: dor à mobilização do colo e anexial bilateral, sem massas. Ecografia sem abcesso tubo-ovárico. Diagnóstico: salpingite aguda (doença inflamatória pélvica). Conduta: ceftriaxona IM, doxiciclina e metronidazol 14 dias, tratar parceiro, rastreio de IST."""),

    # ---------------- 17 sexual health ----------------
    ("en", T, ["HA01.1Z"], """56M, difficulty getting and keeping erections x1yr, previously normal. Morning erections reduced. Libido intact. T2DM, HTN on amlodipine, smoker. Testosterone normal, HbA1c 8.1. No depression. Dx: male erectile dysfunction. Plan: sildenafil 50mg PRN (not on nitrates), lifestyle, glycaemic control."""),
    ("ar", A, ["HA03.0Z"], """الطبيب: ما المشكلة التي تزعجك؟
المريض: أقذف بسرعة كبيرة، تقريباً خلال دقيقة من بداية العلاقة، وهذا يسبب لي ولزوجتي ضيقاً.
الطبيب: منذ متى؟ وهل الانتصاب طبيعي؟
المريض: منذ سنتين تقريباً، الانتصاب جيد.
الطبيب: الفحص طبيعي ولا أعراض بولية. هذا قذف مبكر. سنبدأ بتمارين سلوكية، ويمكن استخدام دابوكستين قبل العلاقة."""),
    ("es", S, ["HA00.Z"], """Mujer 39 años, refiere disminución marcada del deseo sexual desde hace un año, le genera malestar con su pareja. Sin dolor en relaciones. Ánimo normal, no toma antidepresivos. Hormonas tiroideas y prolactina normales. Diagnóstico: disfunción del deseo sexual hipoactivo. Derivo a terapia sexual."""),
    ("fr", T, ["HA20.2"], """Femme 30 ans, douleurs intenses lors de toute tentative de pénétration depuis 1 an (rapports et examens gynécologiques), alors qu'avant les rapports étaient normaux. Anxiété anticipatoire et contraction involontaire. Examen gynécologique normal, pas d'infection, pas de lésion. Diagnostic : trouble de la douleur génito-pelvienne/pénétration, acquis, généralisé. Kinésithérapie périnéale, sexothérapie."""),
    ("en", S, ["HA60"], """17 assigned female at birth, persistent identification as male since early teens, distress with breast development, uses he/him at school, supportive mother. No psychosis. Dx: gender incongruence of adolescence or adulthood. Plan: referral to gender identity service, mental health support."""),
    ("en", S, ["HA02.02"], """34F, unable to reach orgasm for the past 18 months with partner or alone, previously no difficulty. Desire and arousal preserved, no pain with intercourse. Not on SSRIs, mood fine, relationship stable. Gynae exam normal. Dx: anorgasmia, acquired, generalised. Plan: psychosexual therapy referral, sensate focus advice."""),

    # ---------------- 18 pregnancy ----------------
    ("fr", S, ["JA60.0"], """Femme 26 ans, G1P0, 9 SA, nausées et vomissements 3-4 fois par jour depuis 2 semaines, s'alimente un peu, pas de perte de poids, pas de déshydratation, cétonurie négative, ionogramme normal. Diagnostic : hyperémèse gravidique légère. Doxylamine-pyridoxine, petits repas fractionnés."""),
    ("en", T, ["JA01.1"], """27F, LMP 7/52 ago, vaginal spotting and L iliac fossa pain x2/7. BP 118/72, HR 88. Mild LIF tenderness, no guarding. Urine hCG positive, serum 2,100. TVUS: empty uterus, L adnexal mass with ring of fire, small free fluid. Dx: L tubal ectopic pregnancy. Plan: urgent transfer to gynae for methotrexate vs laparoscopy."""),
    ("pt", A, ["JA00.04"], """Médica: Quando começou a perder sangue?
Paciente: Ontem à noite, com cólicas fortes, e saiu um bocado de tecido. Estava grávida de 9 semanas.
Médica: Está com febre? Sangra muito agora?
Paciente: Não tenho febre, agora sangra pouco.
Médica: Tensão 118/74, pulso 82, apirética. O colo está entreaberto, com algum tecido no canal, útero pouco aumentado, sem dor à mobilização. A ecografia mostra restos ovulares de 2 centímetros. É um aborto espontâneo incompleto sem complicações. Vamos fazer misoprostol e reavaliar em 1 semana."""),
    ("en", A, ["JA23"], """Doctor: How have you been feeling?
Patient: Fine, a little swelling in my feet in the evenings. No headaches.
Doctor: Any blurry vision, pain under the ribs?
Patient: No.
Doctor: You're 33 weeks, your booking blood pressure was 112 over 70, today it's 146 over 94 and on repeat 144 over 92. Urine dip shows no protein, and the bloods, platelets and liver tests are normal. The baby is growing well. This is gestational hypertension. We'll start labetalol, and see you twice a week for BP and urine checks."""),
    ("hi", T, ["JA24.0"], """महिला, 24 वर्ष, G1P0, 35 सप्ताह की गर्भावस्था। ANC जाँच में BP 148/96 और 30 मिनट बाद 150/98, पेशाब में प्रोटीन 2+। सिरदर्द, धुंधला दिखना, पेट के ऊपर दर्द नहीं। प्लेटलेट्स, लिवर एंजाइम और क्रिएटिनिन सामान्य। भ्रूण की हलचल ठीक। निदान: हल्का-मध्यम प्री-एक्लेम्पसिया। योजना: लैबेटालोल, अस्पताल में भर्ती व निगरानी, 37 सप्ताह पर प्रसव की योजना।"""),
    ("en", S, ["JA8D.1"], """G2P1 @ 38+3/40, irregular tightenings x6h, no show, membranes intact, FM good. CTG reactive, tightenings 1-2 in 10 irregular. VE: cervix closed, long, posterior, unchanged after 2h. Dx: false labour at term. Plan: home, return if regular contractions, SROM or reduced FM."""),
    ("ar", T, ["JA89.3"], """سيدة 31 سنة، حامل للمرة الثانية، عمر الحمل 32 أسبوعاً. خروج سائل مائي صافٍ من المهبل منذ 5 ساعات، دون طلق. لا حرارة، نبض الجنين 145 منتظم. فحص المنظار: تجمع سائل في القبو الخلفي، اختبار النيترازين إيجابي، عنق الرحم مغلق. التشخيص: تمزق الأغشية المبكر قبل أوانه. الخطة: إدخال المستشفى، كورتيكوستيرويد لنضج رئة الجنين، إريثرومايسين، مراقبة علامات العدوى."""),

    # ---------------- 19 perinatal ----------------
    ("en", A, ["KA87.2"], """Doctor: How old is she now?
Mother: Three weeks, and she's still a bit yellow. She's feeding well, only breast milk.
Doctor: Is her poo yellow and her urine pale?
Mother: Yes, yellow poo, wet nappies all day.
Doctor: She's gained weight nicely, active, liver and spleen not enlarged. The bilirubin is 210, nearly all unconjugated, conjugated bilirubin is normal, blood groups match, thyroid screen normal. This is breast milk jaundice. Keep breastfeeding, no treatment needed, and we'll recheck in a week."""),
    ("sw", T, ["KA60"], """Mtoto mchanga siku 5, alizaliwa nyumbani. Mama anasema hanyonyi vizuri tangu jana, ana homa, analala sana. Joto 38.6, kupumua 68 kwa dakika, kuna chest indrawing kidogo, mwili umelegea, kitovu kiko safi. RBS 3.1. CRP iko juu. Utambuzi: neonatal sepsis. Mpango: kulazwa, ampicillin na gentamicin IV, blood culture, kumweka joto."""),
    ("fr", S, ["KA65.1"], """Nouveau-né de 7 jours, rougeur et suintement autour du cordon depuis 2 jours. Apyrétique, tète bien, tonique. Examen : érythème péri-ombilical de 1 cm, sécrétions purulentes, abdomen souple. Diagnostic : omphalite du nouveau-né. Soins locaux à la chlorhexidine, antibiothérapie orale, contrôle dans 48 h."""),
    ("hi", S, ["KA65.0"], """नवजात, 4 दिन। दोनों आँखों से पीला-गाढ़ा स्राव और पलकों में सूजन 2 दिन से। प्रसव घर पर। जाँच: पलकों में सूजन, पीपयुक्त स्राव, कॉर्निया साफ़। निदान: नवजात शिशु का नेत्रश्लेष्मलाशोथ (ऑफ्थैल्मिया नियोनेटोरम)। योजना: स्राव का ग्राम स्टेन/कल्चर, सेफ्ट्रियाक्सोन, माँ की STI जाँच।"""),
    ("en", S, ["KA63.2"], """2/52 old, white plaques on tongue and inner cheeks not wiping off easily, feeding a bit fussy. Afebrile, thriving, weight up. Mum's nipples sore. Dx: neonatal oral candidosis. Rx: nystatin drops qds x7/7, miconazole for mum's nipples."""),
    ("en", T, ["KB23.1"], """Term male, 39/40, elective C-section, 4h old. Tachypnoea RR 78, mild grunting, no cyanosis, SpO2 96% RA. Afebrile. GBS neg, no maternal fever, membranes ruptured at delivery. CXR: fluid in horizontal fissure, hyperinflation, no consolidation. Improving at 6h. Dx: transient tachypnoea of the newborn. Plan: observe, small frequent feeds, sepsis unlikely - no antibiotics."""),
    ("en", A, ["KA42.1"], """Doctor: What did you notice on his head?
Mother: A soft swelling on the right side, it came up the day after he was born. The midwife used the suction cup at delivery.
Doctor: Is he feeding well, any vomiting, is he sleepy?
Mother: He feeds every three hours, no vomiting, he's alert.
Doctor: He's five days old. There's a firm, fluctuant swelling over the right parietal bone that stops at the suture lines, the skin over it is normal, fontanelle is soft, and his neuro exam is normal. Jaundice level is below the treatment line. This is a cephalohaematoma from the vacuum delivery. It will go down by itself over a few weeks; we'll just watch the jaundice."""),

    # ---------------- 20 developmental anomalies ----------------
    ("ar", S, ["LA40.0"], """رضيع ذكر عمره 3 أسابيع، أحضرته أمه للمتابعة. شق في الشفة العليا من الجهة اليسرى منذ الولادة، الحنك سليم بالفحص. يرضع بزجاجة خاصة ويكتسب الوزن. التشخيص: شق الشفة أحادي الجانب. الخطة: إحالة لفريق جراحة الشفة المشقوقة، الإصلاح في عمر 3 أشهر."""),
    ("en", T, ["LD40.0"], """6/52 old girl, born to 41yo mother, review of postnatal karyotype. Features: upslanting palpebral fissures, flat nasal bridge, single palmar crease, hypotonia, sandal gap. Feeding OK. Karyotype: 47,XX,+21 (free trisomy). Echo: small ASD only. Dx: Down syndrome, complete trisomy 21. Plan: thyroid screen, hearing test, cardiology f/u, genetic counselling."""),
    ("sw", S, ["LB98.00"], """Mtoto wa kiume wiki 2, mguu wa kulia umepinda ndani na chini tangu kuzaliwa. Uchunguzi: equinus, varus, adduction ya forefoot, haurudi kawaida ukijaribu kuunyoosha. Nyonga ziko sawa. Utambuzi: clubfoot (talipes equinovarus) ya kuzaliwa. Mpango: Ponseti casting kila wiki."""),
    ("es", T, ["LB53.1"], """Recién nacido varón, 3 días, en la exploración de rutina se observa meato uretral en la cara ventral del cuerpo del pene, a mitad del tallo, con prepucio incompleto ventral y leve incurvación. Testículos en bolsa bilateral. Micción con chorro adecuado. Diagnóstico: hipospadias peneano. No circuncidar. Derivación a urología pediátrica para corrección entre los 6 y 18 meses."""),
    ("en", A, ["LA31.2"], """Doctor: What's worrying you about the feeding?
Mother: She keeps coming off the breast and clicking, my nipples are really sore, and she's feeding every hour.
Doctor: She's two weeks old and back to birth weight. When she cries her tongue tip is heart-shaped, she can't lift it to the roof of the mouth or poke it past the gum, and the frenulum is short and tight near the tip. Her palate is intact. This is tongue-tie, ankyloglossia, and it's affecting feeding. We'll refer her for frenotomy and get the lactation nurse to see you today."""),
    ("tr", S, ["LB52.1"], """8 aylık erkek bebek, rutin kontrol. Sağ testis doğumdan beri skrotumda ele gelmiyor, inguinal kanalda palpe ediliyor, aşağı indirilemiyor. Sol testis skrotumda. Fıtık yok. Tanı: tek taraflı inmemiş testis. Çocuk cerrahisine sevk, orşiopeksi planı."""),
    ("en", A, ["LB74.0"], """Doctor: Why did the health visitor send you in?
Mother: She said her legs look different and one hip clicked. She was breech and she's my first.
Doctor: She's eight weeks. The thigh skin creases are asymmetrical, the left knee sits lower with hips flexed, and abduction on the left is limited. Ortolani is positive on the left. The hip ultrasound shows a shallow left acetabulum with the femoral head partly displaced, alpha angle 48 degrees; the right hip is normal. This is developmental dysplasia of the left hip. She'll go into a Pavlik harness and see the orthopaedic team this week."""),

    # ---------------- 21 symptoms / signs ----------------
    ("en", T, ["MG26"], """45M, documented fevers 38-38.8 most evenings x4/52. No localising symptoms, no cough, urinary or GI symptoms, no rash. Weight stable. Not travelled. O/E no lymphadenopathy, no murmur, no organomegaly. Malaria RDT x3 neg, blood cultures x2 neg, CXR normal, urine normal, HIV neg, TB GeneXpert sputum neg, abdo USS normal. CRP 34. Dx: fever of unknown origin. Plan: echo, CT chest/abdo, ID referral."""),
    ("de", S, ["MG22"], """35 J., w. Seit 2 Monaten Müdigkeit und Erschöpfung, schläft 8 Stunden. Keine Gewichtsabnahme, kein Fieber, Stimmung stabil, kein Schnarchen. Untersuchung unauffällig. Blutbild, Ferritin, TSH, Glukose, CRP, Leber- und Nierenwerte normal. Diagnose: Müdigkeit ohne fassbare Ursache. Aktivitätsplanung, Wiedervorstellung in 6 Wochen."""),
    ("en", A, ["MG45.Z", "8D89.0"], """Doctor: Tell me what happened.
Patient: I was standing in the queue at the bank, it was hot, I felt light-headed and sweaty and the next thing I was on the floor. My friend said I was out for a few seconds.
Doctor: Any jerking, tongue biting, wetting yourself, chest pain or palpitations before?
Patient: No, nothing like that. I woke up straight away and knew where I was.
Doctor: You're 22, BP 116 over 72 lying and standing, heart sounds normal, ECG is normal. Neuro exam is normal. You blacked out briefly and recovered fully. We'll call it syncope for now, drink more fluids, and come back if it happens again."""),
    ("sw-en", S, ["MD20"], """Kijana miaka 14, analetwa na mzazi, damu imetoka puani leo asubuhi kwa dakika 15, side ya kushoto. Ni mara ya kwanza, hakuna injury, hakuna bleeding mahali pengine. BP 112/70. O/E bleeding imeisha, Little's area ina vessels prominent, hakuna mass. Dx: epistaxis. Plan: first aid advice, naseptin cream, rudi ikirudia."""),
    ("hi-Latn", A, ["ME05.0"], """Doctor: Kitne din se pet saaf nahi ho raha?
Patient: Doctor sahab, do teen mahine se. Hafte mein do baar jaata hoon, bahut zor lagana padta hai, potty sakht hoti hai.
Doctor: Khoon aata hai? Weight kam hua? Pet mein bahut dard?
Patient: Nahi, khoon nahi, weight theek hai. Paani kam peeta hoon, office mein baithe rehta hoon.
Doctor: Pet soft hai, koi mass nahi, PR examination normal. Aap 32 saal ke ho, koi red flag nahi hai. Ye constipation hai. Fibre badhaiye, din mein do teen litre paani, walk kijiye, aur isabgol raat ko lijiye."""),
    ("pt", T, ["ME84.2Z"], """Homem, 38 anos, motorista de autocarro, dor lombar há 10 dias após mudar móveis, sem irradiação para as pernas. Sem febre, sem perda de peso, sem alterações urinárias ou intestinais. Exame: contratura paravertebral lombar, Lasègue negativo bilateral, força e reflexos normais. Diagnóstico: lombalgia aguda. Conduta: manter-se ativo, ibuprofeno, calor local, reavaliar se não melhorar em 4 semanas."""),
    ("zh", S, ["MD12"], """男，50岁，咳嗽3周，干咳为主，无发热、咯血、胸痛、体重下降，不吸烟。听诊双肺清。胸片正常，血常规正常。未服ACEI。诊断：咳嗽，待查。处理：止咳对症，2周后无好转行肺功能及进一步检查。"""),

    # ---------------- 22 injury ----------------
    ("en", S, ["ND14.7Z", "ND14.73"], """24M, rolled R ankle playing football yesterday, able to walk 4 steps immediately after. Swelling and bruising lateral ankle, tender anterior to lateral malleolus, no bony tenderness at malleoli, navicular or 5th MT base (Ottawa negative). Dx: sprain of R ankle. Plan: RICE, ibuprofen, compression bandage, early mobilisation."""),
    ("fr", A, ["NA07.02"], """Médecin : Que s'est-il passé ?
Patient : Je suis tombé de vélo hier, ma tête a heurté le trottoir. Je n'avais pas de casque.
Témoin : Il est resté inconscient environ une minute, puis il s'est réveillé un peu confus.
Médecin : Vous avez vomi, vous avez mal à la tête ?
Patient : J'ai mal à la tête, j'ai vomi une fois hier soir, rien aujourd'hui.
Médecin : Glasgow 15, pupilles symétriques réactives, examen neurologique normal, petite contusion frontale. Le scanner cérébral est normal. C'est une commotion cérébrale avec brève perte de connaissance. Repos, paracétamol, pas d'écrans ni de sport pendant quelques jours, surveillance par votre femme cette nuit."""),
    ("en", T, ["NC32.50"], """67F, slipped on wet floor, fell on outstretched R hand this morning. Pain and swelling R wrist, dinner-fork deformity. NV intact distally, skin intact. XR: extra-articular distal radius fracture with dorsal angulation and dorsal displacement (Colles type), ulnar styloid intact. Dx: Colles fracture R wrist. Plan: haematoma block, closed reduction, backslab, fracture clinic; DEXA for osteoporosis."""),
    ("hi", A, ["ND95.1"], """डॉक्टर: ये कैसे जला?
मरीज़: आज सुबह खाना बनाते समय कुकर की भाप और गरम पानी दाएँ हाथ पर गिर गया।
डॉक्टर: अभी बहुत दर्द है? हाथ ठंडे पानी में रखा था?
मरीज़: हाँ, बहुत जलन है, 10 मिनट नल के पानी में रखा।
डॉक्टर: हाथ के पिछले हिस्से पर लगभग 2% हिस्से में लाल, गीला, दबाने पर सफ़ेद होने वाला जला है, छाले बने हैं, बहुत दर्द है। उँगलियों की हरकत ठीक है। ये हाथ का सतही आंशिक मोटाई वाला जला है। ड्रेसिंग करेंगे, दर्द की दवा, और दो दिन बाद ड्रेसिंग बदलने आइए।"""),
    ("ar", S, ["ND70.0"], """عامل لحام 34 سنة، شعور بجسم غريب ودموع في العين اليمنى منذ أمس بعد العمل دون نظارة واقية. الفحص بالمصباح الشقي: جسم غريب معدني صغير مطمور في القرنية مع حلقة صدأ، الحجرة الأمامية هادئة، حدة البصر 6/9. التشخيص: جسم غريب في القرنية. إزالة الجسم الغريب تحت التخدير الموضعي، قطرة مضاد حيوي، مراجعة بعد يومين."""),
    ("de", T, ["NA23.41"], """Patient, 33 J., gestern Auffahrunfall als angeschnallter Fahrer an der Ampel, Airbag nicht ausgelöst. Seit heute Nacken­schmerzen und Steifigkeit. Kein Bewusstseinsverlust, keine Kribbelparästhesien, keine Schwäche. Befund: paravertebraler Druckschmerz und Muskelhartspann HWS, Rotation schmerzhaft eingeschränkt, Neurologie unauffällig, keine Mittellinien-Druckschmerzhaftigkeit (Canadian C-Spine Rule: kein Röntgen). Diagnose: HWS-Distorsion (Schleudertrauma) mit muskuloskelettalen Zeichen. Analgesie, frühe Mobilisation."""),
    ("en", A, ["NC93.30"], """Doctor: How did you hurt the knee?
Patient: Playing five-a-side, I twisted with my foot planted. It swelled up the next day. Now it sometimes locks and I have to wiggle it to straighten.
Doctor: Does it give way?
Patient: Not really, it just catches.
Doctor: You're 31. There's a small effusion, tenderness on the inside joint line, McMurray's is positive medially, the ligaments are stable, Lachman is negative. The MRI shows a tear in the posterior horn of the medial meniscus, the ACL is intact. So it's a medial meniscus tear. Physio first, and I'll refer you to orthopaedics because of the locking."""),

    # ---------------- 24 factors influencing health ----------------
    ("sw", A, ["QA21.1"], """Daktari: Karibu, nikusaidie nini leo?
Mgonjwa: Nimekuja kuuliza kuhusu njia za kupanga uzazi. Nina mtoto wa miaka miwili na sitaki mimba nyingine sasa hivi.
Daktari: Una shida yoyote ya afya, unavuta sigara, una shinikizo la damu?
Mgonjwa: Hapana, niko mzima.
Daktari: BP ni 112/70, uzito sawa. Tumezungumza kuhusu vidonge, sindano ya miezi mitatu, kipandikizi cha mkono na kitanzi. Chukua muda ufikirie na mume wako, na urudi ukiwa tayari kuchagua njia moja."""),
    ("en", S, ["QA00.1"], """18-month well-child visit. No concerns from mum. Walking, 10 words, feeding well. Wt 50th centile, Ht 50th centile. Exam normal, no squint, hips normal. Vaccines up to date. Dx: routine child health examination. Advice on dental care and safety."""),
    ("en", T, ["QA21.2"], """32F P2, attended for copper IUD insertion as planned after counselling last visit. LMP 6 days ago, pregnancy test neg, no STI symptoms, chlamydia/GC screen neg last month. Speculum: healthy cervix. Uterus sounded to 7cm, anteverted. Cu-IUD inserted without difficulty, strings trimmed to 3cm. Tolerated well. Plan: check strings after next period, review 6/52."""),
    ("pt", S, ["QA01.1"], """Homem, 24 anos, exame admissional para empresa de construção civil. Sem queixas, sem antecedentes relevantes, não fuma. TA 120/78, IMC 23, acuidade visual normal, audiometria normal, exame físico sem alterações. Apto para o trabalho."""),
    ("en", T, ["QC01.8"], """71F, attends for annual flu jab. Well today, afebrile, no acute illness. COPD on tiotropium, stable, no exacerbation this year. No egg or vaccine allergy, no previous reaction. Consent obtained. Quadrivalent inactivated influenza vaccine 0.5ml IM L deltoid, batch recorded. Observed 15 min, no reaction. Pneumococcal already given 2023."""),
    ("en", S, ["QA13"], """48M, smoker 25/day x30 yrs, booked appointment to get help quitting after his brother's MI. No chest pain, no breathlessness. BP 134/82. CO reading 32ppm. Motivated, quit date set for Monday. Discussed varenicline vs NRT, chose varenicline. Seen for smoking cessation counselling; referred to stop smoking service, follow-up 2/52."""),
]


def main():
    review = "--review" in sys.argv
    mms = {r["code"]: r for r in json.load(open(MMS, encoding="utf-8"))}
    dev_codes = set()
    for line in open(DEV, encoding="utf-8"):
        if line.strip():
            dev_codes.update(json.loads(line)["gold"])

    errors = []
    rows = []
    dev_reuse = 0
    for i, (lang, style, gold, text) in enumerate(NOTES, 1):
        nid = f"ho-{i:03d}"
        for g in gold:
            if g not in mms:
                errors.append(f"{nid}: {g} not in MMS")
            elif not mms[g]["leaf"] and g not in JUSTIFIED_NONLEAF:
                errors.append(f"{nid}: {g} is not a leaf and not justified")
        if set(gold) & dev_codes:
            dev_reuse += 1
        if not text.strip() or style not in (T, S, A):
            errors.append(f"{nid}: empty text or bad style")
        chapter = mms[gold[0]]["chapter"] if gold[0] in mms else "??"
        rows.append({"id": nid, "text": text.strip(), "gold": gold, "style": style,
                     "slice": "B", "lang": lang, "chapter": chapter})

    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        errors.append("duplicate ids")

    if review:
        codes = sorted(mms)
        for r in rows:
            for g in r["gold"]:
                if g not in mms:
                    continue
                kids = [c for c in codes if c.startswith(g) and c != g]
                parent = max((c for c in codes if g.startswith(c) and c != g), key=len, default="")
                sibs = [c for c in codes if parent and c.startswith(parent) and c != parent
                        and c != g and len(c) == len(g)]
                print(f"{r['id']} {r['lang']:7} {g} {mms[g]['title']}")
                print(f"    parent {parent} {mms[parent]['title'] if parent else ''}")
                for c in sibs:
                    print(f"    sib  {c} {mms[c]['title']}")
                for c in kids:
                    print(f"    kid  {c} {mms[c]['title']}")

    if errors:
        print("ERRORS:\n  " + "\n  ".join(errors))
        sys.exit(1)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def show(name, key):
        c = collections.Counter(key(r) for r in rows)
        print(f"{name}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))

    print(f"wrote {len(rows)} notes to {OUT.relative_to(ROOT)}")
    show("chapter", lambda r: r["chapter"])
    show("lang", lambda r: r["lang"])
    show("style", lambda r: r["style"])
    show("gold count", lambda r: len(r["gold"]))
    non_en = sum(r["lang"] != "en" for r in rows)
    print(f"non-English {non_en}/{len(rows)} = {non_en / len(rows):.0%}")
    print(f"notes reusing a dev gold code: {dev_reuse} ({dev_reuse / len(rows):.0%})")


if __name__ == "__main__":
    main()
