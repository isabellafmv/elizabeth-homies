"""WP2: keyword search (BM25) over the PUBLIC documents, one entry per page.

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
    "interval": "abstand intervall", "together": "gleichzeitig koadministration",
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


class Index:
    def __init__(self, pages: list[Page]):
        self.pages = pages
        self.tf = [Counter(tokens(p.text)) for p in pages]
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

    def search(self, query: str, k: int = 5) -> list[Hit]:
        terms = expand(query)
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


def build_index(d: dict) -> Index:
    """d: sources.json-shaped {doc_id: {pages: [...], public?}}. Only public documents."""
    pages = [Page(doc_id, p["page"], p["text"])
             for doc_id in sorted(d) if is_public(doc_id, d[doc_id]) for p in d[doc_id]["pages"]]
    return Index(pages)


@lru_cache
def index() -> Index:
    return build_index(docs())


def search(query: str, k: int = 5) -> list[Hit]:
    return index().search(query, k)
