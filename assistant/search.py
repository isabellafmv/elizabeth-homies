"""WP2: keyword search (BM25) over the PUBLIC documents, one entry per window of whole
sentences (~420 characters) of a page. German compounds and hyphenated words also count as
their parts ("Grippeimpfung" finds "Grippewelle", "RSV-Impfung" finds "RSV").

Indexed: every document in sources.json marked public (column 'Public' of
04_Sources_metadata.xlsx, or the D-prefix rule for data built before that column;
sources.store.is_public). Never the booklets, never the GSK-compiled cantonal table
(T01): docs/counter-assistant.md. A new public document is searchable after
scripts/update_data.py --promote and a restart (the index is built at startup).
Each hit carries a verbatim passage cut out of the page text, so
sources.store.quote_found() accepts it like any rule citation.
No model, no vector store: ~90 pages, pure Python, deterministic.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from sources.store import docs, is_public

K1, B = 1.5, 0.75
PASSAGE_CHARS = 420

STOPWORDS = set("""
der die das den dem des ein eine einer eines einem und oder in im ist sind mit von zu
für auf bei nicht auch als an aus wie wird werden nach sich es sie er wir ich kann
le la les un une des du de et ou en est sont avec pour par dans sur au aux pas qui que
the a an and or of to in is are for on with by be it this that what when which who why
il lo gli i e o di da per con su non che
""".split())

# Questions come in DE/FR/EN/IT, the documents are German: map common terms to
# the words the documents use. Keys are folded (no accents: "vergutet"). Explicit, no model.
SYNONYMS = {
    "shingles": "herpes zoster gürtelrose", "zona": "herpes zoster gürtelrose",
    "fuoco": "herpes zoster", "gurtelrose": "gürtelrose herpes zoster",
    "flu": "influenza grippe", "grippe": "influenza grippe", "influenza": "influenza grippe",
    "tetanus": "tetanus starrkrampf", "tetanos": "tetanus", "tetano": "tetanus",
    "whooping": "pertussis keuchhusten", "coqueluche": "pertussis keuchhusten", "pertosse": "pertussis",
    "pneumococcal": "pneumokokken", "pneumocoque": "pneumokokken", "pneumococco": "pneumokokken",
    "meningococcal": "meningokokken", "meningocoque": "meningokokken", "meningococco": "meningokokken",
    "tbe": "fsme zeckenenzephalitis", "tick": "fsme zecken", "tiques": "fsme zecken", "zecche": "fsme zecken",
    "rsv": "rsv synzytial", "vrs": "rsv synzytial",
    "covid": "covid-19", "corona": "covid-19",
    "pregnant": "schwangere schwangerschaft", "pregnancy": "schwangerschaft schwangere",
    "enceinte": "schwangere schwangerschaft", "grossesse": "schwangerschaft", "incinta": "schwangere",
    "booster": "auffrischimpfung", "rappel": "auffrischimpfung", "richiamo": "auffrischimpfung",
    "covered": "vergütung kostenübernahme okp", "reimbursed": "vergütung okp",
    "rembourse": "vergütung okp",
    "gedeckt": "vergütung kostenübernahme okp", "bezahlt": "vergütung kostenübernahme",
    "vergutet": "vergütung kostenübernahme", "ubernimmt": "kostenübernahme vergütung",
    "ubernommen": "kostenübernahme vergütung", "kasse": "okp kostenübernahme", "remboursement": "vergütung okp", "rimborsato": "vergütung okp",
    "pharmacy": "apotheke apotheken", "pharmacie": "apotheke apotheken", "farmacia": "apotheke apotheken",
    "pharmacist": "apothekerinnen apotheker", "pharmacien": "apotheker",
    "prescription": "ärztliche anordnung verordnung", "ordonnance": "ärztliche anordnung verordnung",
    "doctor": "arzt ärztin ärztlich", "medecin": "arzt ärztlich",
    "immunocompromised": "immunschwäche immunsuppression", "immunodeficiency": "immunschwäche",
    "side": "nebenwirkungen", "effects": "nebenwirkungen", "dose": "dosis dosen", "doses": "dosen dosis",
    "age": "alter jahren", "older": "älter", "elderly": "älter",
    "interval": "abstand intervall minimalabstand mindestabstand", "together": "gleichzeitig koadministration",
    "intervalle": "abstand intervall minimalabstand mindestabstand", "intervallo": "abstand intervall minimalabstand",
    "abstand": "abstand minimalabstand mindestabstand intervall", "warten": "abstand minimalabstand mindestabstand",
    "mindestabstand": "mindestabstand minimalabstand abstand", "minimalabstand": "minimalabstand mindestabstand abstand",
    "wait": "abstand minimalabstand", "attendre": "abstand minimalabstand",
    # The plan says "Blutungsneigung" / "Antikoagulation" (D01): a question about anticoagulants
    # must find that passage, or the model answers from general knowledge (it suggested s.c.).
    "antikoagulanzien": "antikoagulation blutungsneigung", "antikoagulantien": "antikoagulation blutungsneigung",
    "blutverdunner": "antikoagulation blutungsneigung", "gerinnungshemmer": "antikoagulation blutungsneigung",
    "anticoagulants": "antikoagulation blutungsneigung", "anticoagulant": "antikoagulation blutungsneigung",
    "anticoagulanti": "antikoagulation blutungsneigung", "anticoagulation": "antikoagulation blutungsneigung",
    # Pharmacists' words -> the plan's words (from the 100 counter questions, tests/
    # assistant_pharmacist_questions.yaml): the model's own search terms missed these passages.
    "impfausweis": "impfausweis dokumentiert dokumentation nachgewiesen", "impfdokumentation": "dokumentiert dokumentation",
    "impfstatus": "impfstatus dokumentiert ungeimpft", "impfbedarf": "nachholimpfung impfstatus",
    "kontraindikation": "kontraindikation kontraindiziert vorsichtsmassnahmen",
    "kontraindikationen": "kontraindikation kontraindiziert vorsichtsmassnahmen",
    "kontraindiziert": "kontraindiziert kontraindikation vorsichtsmassnahmen",
    "impfreaktion": "unerwünschte impferscheinungen uie reaktion", "impfreaktionen": "unerwünschte impferscheinungen uie reaktionen",
    "nebenwirkung": "unerwünschte impferscheinungen uie", "nebenwirkungen": "unerwünschte impferscheinungen uie",
    "lebendimpfstoff": "lebendimpfstoffe attenuierte", "lebendimpfstoffe": "lebendimpfstoffe attenuierte",
    "totimpfstoff": "inaktivierte impfstoffe", "totimpfstoffe": "inaktivierte impfstoffe",
    "verspatet": "nachholimpfung unterbrochen intervall", "verspaetet": "nachholimpfung unterbrochen intervall",
    "vergessen": "nachholimpfung unterbrochen", "unterbrochene": "unterbrochen nachholimpfung",
    "fortsetzen": "fortgesetzt unterbrochen nachholimpfung", "fortgesetzt": "fortgesetzt unterbrochen",
    "kombinationsimpfstoff": "kombinationsimpfstoff kombinationsimpfstoffe", "monovalent": "monovalenten einzelimpfstoff",
    "stillen": "stillzeit stillende", "stillende": "stillzeit stillende", "stillzeit": "stillzeit stillende",
    "schema": "impfschema", "beschleunigt": "beschleunigtes schnellschema", "beschleunigtes": "beschleunigtes schnellschema",
    "ausland": "ausland ausländischen", "auslandisch": "ausland ausländischen", "auslandischen": "ausland ausländischen",
}



def fold(s: str) -> str:
    """Lowercase, strip accents and soft hyphens (ä -> a, é -> e)."""
    s = unicodedata.normalize("NFKD", s.replace("­", "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9\-]*[a-z0-9]|[a-z0-9]", fold(s))
            if len(t) > 1 and t not in STOPWORDS]


def expand(query: str) -> list[str]:
    out = []
    for t in tokens(query):
        out.append(t)
        if t in SYNONYMS:
            out += tokens(SYNONYMS[t])
    return out


@dataclass(frozen=True)
class Page:
    doc_id: str
    page: int
    text: str


@dataclass(frozen=True)
class Hit:
    doc_id: str
    page: int
    quote: str     # verbatim slice of the page text
    score: float


MIN_PART = 4  # shortest part of a split compound ("Grippe|impfung", not "Gr|ippe")


def split_compound(t: str, vocab: set[str]) -> list[str]:
    """German compounds: 'grippeimpfung' -> ['grippe', 'impfung'], 'grippewelle' -> ['grippe']:
    the longest first part that is a word of the documents (also before a linking s), and the
    rest if it is a word too. [] if no split. Deterministic, no dictionary but the documents."""
    if "-" in t:  # 'rsv-impfung' -> 'rsv', 'impfung' (and each part split again)
        parts = [x for x in t.split("-") if len(x) > 1]
        return parts + [y for x in parts for y in split_compound(x, vocab)]
    if len(t) < 2 * MIN_PART:
        return []
    for i in range(len(t) - MIN_PART, MIN_PART - 1, -1):
        head, tail = t[:i], t[i:]
        if head.endswith("s") and head not in vocab and head[:-1] in vocab and len(head) > MIN_PART:
            head = head[:-1]
        if head in vocab:  # the tail counts too if it is a word ('grippe|welle': 'welle' may not be)
            return [head] + ([tail] if tail in vocab else [])
    return []


class Index:
    def __init__(self, pages: list[Page]):
        self.pages = pages
        plain = [tokens(p.text) for p in pages]
        self.vocab = {t for ts in plain for t in ts}
        # Each compound also counts as its parts, so 'Grippeimpfung' meets 'Grippewelle' and 'Impfung'.
        self.tf = [Counter(ts + [x for t in ts for x in self._parts(t)]) for ts in plain]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(len(self.len), 1)
        df = Counter(t for c in self.tf for t in c)
        n = len(pages)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def _score(self, i: int, terms: list[str]) -> float:
        tf, dl, s = self.tf[i], self.len[i], 0.0
        for t in set(terms):
            f = tf.get(t, 0)
            if f:
                s += self.idf[t] * f * (K1 + 1) / (f + K1 * (1 - B + B * dl / self.avg))
        return s

    def _parts(self, t: str) -> list[str]:
        return _split_cached(t, self)

    def search(self, query: str, k: int = 5) -> list[Hit]:
        terms = expand(query)
        terms += [x for t in terms for x in self._parts(t)]
        if not terms:
            return []
        scored = sorted(((self._score(i, terms), i) for i in range(len(self.pages))), reverse=True)
        hits = []
        for score, i in scored[:k]:
            if score <= 0:
                break
            p = self.pages[i]
            hits.append(Hit(p.doc_id, p.page, passage(p.text, terms), round(score, 3)))
        return hits


_SPLITS: dict[tuple[int, str], list[str]] = {}


def _split_cached(t: str, index: "Index") -> list[str]:
    key = (id(index), t)
    if key not in _SPLITS:
        _SPLITS[key] = split_compound(t, index.vocab)
    return _SPLITS[key]


def passage(text: str, terms: list[str]) -> str:
    """The best window of sentences, cut verbatim out of `text` (never rewritten)."""
    want = set(terms)
    bounds = [0] + [m.end() for m in re.finditer(r"(?<=[.;:!?])\s+", text)] + [len(text)]
    sents = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1) if bounds[i] < bounds[i + 1]]
    if not sents:
        return text[:PASSAGE_CHARS].strip()
    best = max(range(len(sents)), key=lambda j: (len(want & set(tokens(text[sents[j][0]:sents[j][1]]))), -j))
    start, end = sents[best]
    j = best
    while end - start < PASSAGE_CHARS and j + 1 < len(sents):  # grow forward up to the limit
        j += 1
        end = sents[j][1]
    if end - start > PASSAGE_CHARS * 2:  # one very long "sentence" (tables): cut at a word
        cut = text.rfind(" ", start, start + PASSAGE_CHARS * 2)
        end = cut if cut > start else start + PASSAGE_CHARS * 2
    return text[start:end].strip()


def chunks(text: str) -> list[str]:
    """A page cut into consecutive windows of whole sentences, about PASSAGE_CHARS each, each a
    verbatim slice of the page. Searching windows, not pages, finds the sentence that answers
    (e.g. the flu timing line on a page about who should get the flu vaccine)."""
    bounds = [0] + [m.end() for m in re.finditer(r"(?<=[.;:!?])\s+", text)] + [len(text)]
    out, start = [], 0
    for end in bounds[1:]:
        if end - start >= PASSAGE_CHARS:
            out.append((start, end))
            start = end
    if start < len(text):
        out.append((start, len(text)))
    res = []
    for a, b in out:
        if b - a > PASSAGE_CHARS * 2:  # one very long "sentence" (tables): cut at words
            while b - a > PASSAGE_CHARS * 2:
                cut = text.rfind(" ", a, a + PASSAGE_CHARS * 2)
                cut = cut if cut > a else a + PASSAGE_CHARS * 2
                res.append(text[a:cut])
                a = cut
        res.append(text[a:b])
    return [c.strip() for c in res if c.strip()]


def build_index(d: dict) -> Index:
    """d: sources.json-shaped {doc_id: {pages: [...], public?}}. Only public documents."""
    pages = [Page(doc_id, p["page"], c)
             for doc_id in sorted(d) if is_public(doc_id, d[doc_id])
             for p in d[doc_id]["pages"] for c in chunks(p["text"])]
    return Index(pages)


@lru_cache
def index() -> Index:
    return build_index(docs())


def search(query: str, k: int = 5) -> list[Hit]:
    return index().search(query, k)
