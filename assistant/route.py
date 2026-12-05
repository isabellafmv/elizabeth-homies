"""WP2: send rule questions to the rules, only knowledge questions to the model path.

"When is dose 2?", "Flu and shingles today?", "May I give it here?", "Is it covered
for her?" are decided by the engine and the canton layer: the answer is the result
card, never a chatbot. "Why is RSV not covered?" is a knowledge question: it is
answered from document passages. Keyword rules in DE/FR/EN/IT, no model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from assistant import risk_table
from assistant.search import fold
from contracts.models import Vaccine

# Explanation questions go to the documents even if they mention a rule topic.
WHY = re.compile(r"^\s*(warum|wieso|weshalb|why|pourquoi|perche|wozu|was bedeutet|what does|qu'est-ce que)\b")
# General questions about postponing, contraindications or daily life are knowledge, not this patient's
# schedule: "Wann muss eine Impfung wegen akuter Krankheit verschoben werden?"
KNOWLEDGE = re.compile(r"\b(verschieb\w*|verschoben|aufschieb\w*|aufgeschoben|postpon\w*|delay\w*|"
                       r"report\w*|differ\w*|rinvi\w*|rimand\w*|kontraindikation\w*|"
                       r"contre-indication\w*|contraindication\w*|controindicazion\w*|"
                       # everyday questions around a vaccination: "Darf ich danach Alkohol trinken?"
                       r"alkohol|alcool|alcol|alcohol|trinken|boire|bere|drink\w*|sport\w*|autofahren|"
                       r"conduire|guidare|driving|duschen|douche|doccia|shower\w*|"
                       # "Darf ich innerhalb der Serie den Hersteller wechseln?" is about products, not permission
                       r"hersteller\w*|fabricant\w*|manufacturer\w*|produttor\w*)")

# topic -> patterns on the folded question (accents removed, lower case)
TOPICS: list[tuple[str, re.Pattern]] = [
    # Same-visit first: "Was kann ich zusammen impfen?" is about combining, not permission.
    ("coadministration", re.compile(
        r"\b(gleichzeitig|zusammen|am selben tag|same (day|visit)|together|at the same time|"
        r"en meme temps|le meme jour|ensemble|lo stesso giorno|insieme|contemporaneamente)\b")),
    ("permission", re.compile(
        r"\b(darf ich|durfen wir|darf man|duerfen|dürfen sie|durfen sie|konnen sie .*impfen|"
        r"(kann ich|konnen wir|kann man)\b.*\b(impfen|geben|verabreichen|spritzen)\b|"
        r"may i|can i (give|vaccinate)|you (can|may) (give|vaccinate)|can be vaccinated|am i allowed|allowed here|"
        r"erlaubt|zugelassen in der apotheke|hier impfen|puis-je|peut-on|pouvez|pouvons|peut etre vaccin|"
        r"ai-je le droit|autorise|posso|potete|puo essere vaccinat|si puo|e consentito|consentit)\w*|"
        # "Braucht sie eine ärztliche Verordnung?" is about permission, not about being due.
        r"\b(braucht|brauche|brauchen|benotigt|need\w*|faut-il|besoin d'une|serve|occorre)\b.*"
        r"\b(verordnung|anordnung|rezept|prescription|medical order|doctor'?s order|ordonnance|"
        r"prescrizione|ricetta)")),
    ("schedule", re.compile(
        r"\b(wann|when|quand|quando)\b.*\b(dosis|dose|impfung|impfen|booster|auffrisch\w*|rappel|richiamo|"
        r"next|nachste|prochaine|prossima|vaccin\w*)|"
        r"\b(nachste dosis|zweite dosis|dose 2|2\. dosis|next dose|second dose|deuxieme dose|"
        r"prochaine dose|seconda dose|prossima dose)\b")),
    ("due", re.compile(
        r"\b(fallig|faellig|is (she|he|it) due|due for|braucht (sie|er)|needs? (a |the )?(booster|vaccin)|"
        r"a-t-(il|elle) besoin|doit-(il|elle)|ha bisogno)\b")),
    ("coverage", re.compile(
        r"\b(bezahlt|ubernimmt|uebernimmt|kasse|krankenkasse|covered|reimbursed|rembours\w*|rimbors\w*|"
        r"okp|lamal|kvg|grundversicherung|pays?)\b")),
]

VACCINE_WORDS = {
    Vaccine.influenza: r"grippe|influenza|flu",
    Vaccine.covid19: r"covid|corona|sars",
    Vaccine.tbe: r"fsme|tbe|zecke|tique|zecca|encephalit",
    Vaccine.herpes_zoster: r"zoster|gurtelrose|shingles|zona|fuoco di sant",
    Vaccine.dtp: r"tetanus|tetanos|tetano|diphther|dipht|pertussis|keuchhusten|coqueluche|pertosse|dtpa|\bdt\b|\btd\b",
    Vaccine.pneumococcal: r"pneumo",
    Vaccine.meningococcal: r"mening",
    Vaccine.rsv: r"\brsv\b|\bvrs\b|synzytial|syncytial",
}


# Two vaccines joined by one of these words ("Grippe mit Covid impfen", "flu and covid",
# "les deux") is a same-visit question, even without "zusammen" / "gleichzeitig".
COMBINE = re.compile(r"\b(mit|und|plus|beide|beiden|kombinier\w*|with|and|both|combin\w*|avec|et|"
                     r"les deux|con|e|entrambi|insieme)\b")


# "Was muss eine 65-jährige Frau für Impfungen haben?", "Welche Impfungen sind generell nötig?":
# a list over the eight vaccines. Answered by the rules for every vaccine (service._overview),
# never by a model: a model's list leaves vaccines out. Asks which vaccines, with a need word or
# an age; travel and pregnancy go to the documents (the eight cards don't cover a journey, and
# pregnancy is a fact the rules need from the session).
OVERVIEW_ASK = re.compile(r"\b(welche\w*|was fur|which|what|quel\w*|quali|quale)\b.*"
                          r"\b(impf\w*|vaccin\w*|shots?|immuni[sz]\w*)|"
                          r"\bwas\b.*\bfur\s+(impf\w*|vaccin\w*)")  # "Was muss sie für Impfungen haben?"
OVERVIEW_NEED = re.compile(r"\b(generell|allgemein\w*|notwendig\w*|notig\w*|braucht|brauche\w*|muss|mussen|"
                           r"empfohlen\w*|sollte\w*|haben|need\w*|recommend\w*|should|must|required|"
                           r"besoin|recommand\w*|necessaire\w*|faut|doit|doivent|"
                           r"servono|serve|necessar\w*|consigliat\w*|raccomandat\w*|deve|devono)\b")
OVERVIEW_NOT = re.compile(r"\b(reise\w*|travel\w*|voyage\w*|viaggi\w*|ausland|schwanger\w*|pregnan\w*|"
                          r"enceinte|grossesse|incinta|gravidanza|still\w*|allaitement|breastfeed\w*|"
                          # a condition, a job, contacts, reporting or the plan's changes: the documents
                          # answer these ("bei fehlender Milzfunktion", "im Gesundheitswesen"), the eight
                          # cards for an age do not. A plain chronic illness ("mit Diabetes") stays: the
                          # cards say what depends on it.
                          r"therap\w*|immun\w*|milz|asplen\w*|spleen|leber\w*|liver|foie|fegato|niere\w*|"
                          r"kidney\w*|renal\w*|herz\w*|heart|coeur|cuore|lunge\w*|lung\w*|poumon\w*|polmon\w*|"
                          r"gesundheitswesen|gesundheitsberuf\w*|beruf\w*|tatigkeit|health ?care|sante|sanitari\w*|"
                          r"kontakt\w*|contact\w*|neugebor\w*|newborn\w*|nouveau-ne\w*|neonat\w*|saugling\w*|"
                          r"swissmedic|meld\w*|geander\w*|anderung\w*|ausgabe|vorherig\w*|changed|modifi\w*|"
                          r"angaben|befund\w*|abklar\w*|reaktion\w*|reaction\w*|allerg\w*|kontraindi\w*)")
# An age in years, as typed: "65 jährige", "65-Jährige", "ab 65", "65 ans", "65-year-old", "di 65 anni";
# a follow-up may be the bare number ("65", "65 Jahre"). Read locally, never sent.
AGE = re.compile(r"\b(\d{1,3})\s*-?\s*(jahrig\w*|jahre?n?\b|j\.|ans?\b|years?\b|yrs?\b|anni\b|anno\b)|"
                 r"\b(?:ab|uber|mit|over|from|aged?|des|a partir de|dai|da)\s+(\d{1,3})\b|^\s*(\d{1,3})\s*\??\s*$")
SEX_F = re.compile(r"\b(frau|frauen|patientin|seniorin|woman|women|female|femme|femmes|patiente|donna|donne|"
                   r"paziente donna|signora)\b")
SEX_M = re.compile(r"\b(mann|manner|herr|patient|senior|men|male|homme|hommes|uomo|uomini|signore)\b")
MAX_AGE = 120


def age_in(question: str) -> int | None:
    """The age in years a question names, if any (0-120)."""
    m = AGE.search(fold(question))
    if not m:
        return None
    age = int(next(g for g in m.groups() if g and g.isdigit()))
    return age if age <= MAX_AGE else None


def sex_in(question: str) -> str:
    q = fold(question)
    if SEX_F.search(q):
        return "f"
    return "m" if SEX_M.search(q) else "unknown"


def overview(question: str) -> bool:
    q = fold(question)
    return bool(OVERVIEW_ASK.search(q) and (OVERVIEW_NEED.search(q) or age_in(question) is not None)
                and not OVERVIEW_NOT.search(q))


@dataclass(frozen=True)
class Route:
    route: str               # "rules" | "model"
    topic: str | None        # rule topic when route == "rules"
    vaccines: list[Vaccine]


def vaccines_in(question: str) -> list[Vaccine]:
    q = fold(question)
    return [v for v, pat in VACCINE_WORDS.items() if re.search(pat, q)]


def rule_topic(text: str) -> str | None:
    """The rule topic a text talks about, if any. No 'why' exemption: used on model
    summaries (assistant/service.py), where any rule-like statement is dropped."""
    q = fold(text)
    return next((topic for topic, pat in TOPICS if pat.search(q)), None)


def route(question: str) -> Route:
    vs = vaccines_in(question)
    if not WHY.search(fold(question)) and not KNOWLEDGE.search(fold(question)):
        if len(vs) >= 2 and COMBINE.search(fold(question)):
            return Route("rules", "coadministration", vs)
        topic = rule_topic(question)
        # "Welche Impfungen braucht sie?" reads as 'due' without a vaccine: the overview of all eight.
        if not vs and topic in (None, "due", "schedule") and overview(question):
            return Route("rules", "overview", vs)
        if not vs and topic in (None, "due", "schedule") and risk_table.asks_which(question) \
                and risk_table.rows_for(question):
            # "Welche Impfungen bei chronischer Lebererkrankung?": Impfplan Tabelle 5, a lookup.
            return Route("rules", "risk_table", vs)
        if topic:
            return Route("rules", topic, vs)
    return Route("model", None, vs)


FOLLOW_UP_WORDS = 6  # "und Covid?", "und bei Männern?", "what about RSV?"


def route_in_chat(question: str, previous: list[str]) -> Route:
    """route() with the chat's earlier questions (newest last): a question that names no vaccine
    takes the vaccines of the last one that did; a short follow-up of a rule question with no
    rule wording of its own ("und Covid?") is the same rule question for its vaccines."""
    r = route(question)
    if not previous:
        return r
    vs = r.vaccines or next((vaccines_in(q) for q in reversed(previous) if vaccines_in(q)), [])
    last = route(previous[-1])
    short = len(fold(question).split()) <= FOLLOW_UP_WORDS
    if r.route == "model" and short and last.route == "rules" and not WHY.search(fold(question)):
        if last.topic == "coadministration":
            vs = list(dict.fromkeys(last.vaccines + vs))
            return Route("rules", "coadministration", vs) if len(vs) >= 2 else Route("model", None, vs)
        return Route("rules", last.topic, vs)
    if r.route == "model" and last.topic == "overview" and age_in(question) is not None and not vaccines_in(question):
        # The answer to "Für welches Alter?" ("65", "für eine 70-Jährige"), however it is phrased.
        return Route("rules", "overview", [])
    return Route(r.route, r.topic, vs)
