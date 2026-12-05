"""WP2: send rule questions to the rules, only knowledge questions to the model path.

"When is dose 2?", "Flu and shingles today?", "May I give it here?", "Is it covered
for her?" are decided by the engine and the canton layer: the answer is the result
card, never a chatbot. "Why is RSV not covered?" is a knowledge question: it is
answered from document passages. Keyword rules in DE/FR/EN/IT, no model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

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
                       r"conduire|guidare|driving|duschen|douche|doccia|shower\w*)")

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
    return Route(r.route, r.topic, vs)
