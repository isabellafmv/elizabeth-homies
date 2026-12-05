"""WP2: make the pharmacist's question safe to leave the pharmacy. No model.

1. Exact match on values the session already knows (name and birth date from the
   booklet's first page, dates and lot numbers from the history) -> [NAME], [DATE], [LOT].
2. Patterns: e-mail, AHV/AVS, phone, insurance and other long numbers, dates,
   addresses, names after a title (Frau X, Mme X), lot numbers, exact ages (-> age band).
3. The patient context is written by the app, coarsened: age band, pharmacy canton,
   vaccines with dose counts and "about N months ago". Never names, exact dates,
   products, lots or health answers.

Deterministic and unit-tested (tests/test_assistant.py, with the five booklets).
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass

from contracts.models import PatientFacts

MONTHS = (
    "januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    "janvier|février|fevrier|mars|avril|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    "january|february|march|may|june|july|october|december|"
    "gennaio|febbraio|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|dicembre"
)
TITLE = r"(?:Herrn?|Frau|Hr\.|Fr\.|Monsieur|Madame|Mme\.?|M\.|Mr\.?|Mrs\.?|Ms\.?|Signora|Signor|Sig\.(?:ra)?)"
CAP = r"[A-ZÄÖÜÀ-Ý][\wÀ-ÿ'’-]+"
# Vaccine and product-type codes that look like lot numbers but are not personal.
NOT_LOTS = {"COVID-19", "PCV13", "PCV15", "PCV20", "PCV21", "PPV23", "PPSV23", "MENACWY", "MENB",
            "DTPA-IPV", "HPV9", "4CMENB", "MENACWY-TT", "SARS-COV-2", "H1N1", "H3N2"}

# (kind, pattern). Order matters only for overlaps: the earliest, then longest span wins.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("AHV", re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+41|0041|0)\s?\d{2}[\s./-]?\d{3}[\s./-]?\d{2}[\s./-]?\d{2}\b")),
    ("NUMBER", re.compile(r"\b\d[\d\s]{6,}\d\b")),  # insurance card, patient or case numbers
    ("DATE", re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b")),
    ("DATE", re.compile(r"\b\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?(?:\d{4}|\d{2})\b")),
    ("DATE", re.compile(rf"\b\d{{1,2}}\.?\s+(?:{MONTHS})\.?\s+\d{{2,4}}\b", re.I)),
    ("DATE", re.compile(r"\b\d{1,2}\.\d{1,2}\.(?!\d)")),
    ("ADDRESS", re.compile(r"\b[\wÀ-ÿ-]*(?:strasse|straße|str\.|weg|gasse|platz|allee|rain)\s+\d+\w?\b", re.I)),
    ("ADDRESS", re.compile(r"\b(?:rue|chemin|ch\.|avenue|av\.|route|rte|place|via|viale|piazza)\s+(?:[\wÀ-ÿ'’-]+\s+){0,4}\d+\w?\b", re.I)),
    ("ADDRESS", re.compile(rf"(?<![\d./-])\b[1-9]\d{{3}}\s+{CAP}")),  # postcode + town, not a date's year
    ("NAME", re.compile(rf"\b{TITLE}\s+{CAP}(?:\s+{CAP})?")),
    ("LOT", re.compile(r"\b(?:lot|ch\.-?\s?b\.?|charge)\s*:?\s*[A-Z0-9][A-Z0-9-]{3,}\b", re.I)),
    ("LOT", re.compile(r"\b(?=[A-Z0-9-]*\d)(?=[A-Z0-9-]*[A-Z])[A-Z0-9][A-Z0-9-]{4,11}\b")),
]
AGE = re.compile(
    r"\b(\d{1,3})\s?(?:-\s?)?(?:jährige[nrs]?|jährig|jahre?n?|j\.|ans?|years?(?:[\s-]old)?|y/?o|yo|anni|enne)(?!\w)",
    re.I,
)


@dataclass(frozen=True)
class Redaction:
    kind: str
    start: int
    end: int
    replacement: str


def _fold_same_length(s: str) -> str:
    """Accent- and case-insensitive copy of s with the SAME length (é -> e, Ä -> a)."""
    out = []
    for c in s:
        f = unicodedata.normalize("NFKD", c)
        f = "".join(x for x in f if not unicodedata.combining(x)).lower()
        out.append(f[:1] if len(f) >= 1 else c)
    return "".join(out)


def age_band(age: int) -> str:
    lo = age // 5 * 5
    return f"{lo}–{lo + 4}"


def date_variants(d: dt.date) -> set[str]:
    """How a known date may be typed: 02.08.1959, 2.8.59, 02/08/1959, 1959-08-02 ..."""
    ds, ms = [str(d.day), f"{d.day:02d}"], [str(d.month), f"{d.month:02d}"]
    ys = [str(d.year), f"{d.year % 100:02d}"]
    out = {d.isoformat()}
    for a in ds:
        for b in ms:
            for y in ys:
                for sep in (".", "/", "-"):
                    out.add(f"{a}{sep}{b}{sep}{y}")
            out.add(f"{a}.{b}.")
    return out


def _known_spans(text: str, names: list[str], dates: list[dt.date], lots: list[str],
                 addresses: list[str]) -> list[Redaction]:
    folded = _fold_same_length(text)
    spans: list[Redaction] = []

    def add(kind: str, needle: str, word: bool = True):
        n = _fold_same_length(needle.strip())
        if len(n) < 2:
            return
        pat = rf"(?<![\w]){re.escape(n)}(?![\w])" if word else re.escape(n)
        for m in re.finditer(pat, folded):
            spans.append(Redaction(kind, m.start(), m.end(), f"[{kind}]"))

    for name in names:
        add("NAME", name)
        for part in re.split(r"[\s-]+", name):  # "Pierre-Alain Rochat" -> Pierre, Alain, Rochat
            if len(part) >= 3:
                add("NAME", part)
    for d in dates:
        for v in date_variants(d):
            add("DATE", v)
    for lot in lots:
        add("LOT", lot)
    for a in addresses:
        add("ADDRESS", a)
    return spans


def _pattern_spans(text: str) -> list[Redaction]:
    spans = []
    for kind, pat in PATTERNS:
        for m in pat.finditer(text):
            if kind == "LOT" and m.group(0).upper() in NOT_LOTS:
                continue
            spans.append(Redaction(kind, m.start(), m.end(), f"[{kind}]"))
    for m in AGE.finditer(text):
        age = int(m.group(1))
        if age <= 120:
            spans.append(Redaction("AGE", m.start(), m.end(), f"[AGE {age_band(age)}]"))
    return spans


def _merge(spans: list[Redaction]) -> list[Redaction]:
    """Non-overlapping spans: earliest first, then the longest."""
    out: list[Redaction] = []
    for s in sorted(spans, key=lambda r: (r.start, -(r.end - r.start))):
        if out and s.start < out[-1].end:
            if s.end > out[-1].end:  # overlap that reaches further: extend, keep first kind
                last = out[-1]
                out[-1] = Redaction(last.kind, last.start, s.end, last.replacement)
            continue
        out.append(s)
    return out


def lots_from_history(facts: PatientFacts) -> list[str]:
    """Lot numbers the reader saw (raw_text 'Lot: AC37B514BA')."""
    found = []
    for h in facts.history:
        for m in re.finditer(r"\blot\s*:?\s*([A-Z0-9][A-Z0-9-]{3,})", h.raw_text or "", re.I):
            found.append(m.group(1))
    return found


def scrub(text: str, *, names: list[str] = (), dates: list[dt.date] = (), lots: list[str] = (),
          addresses: list[str] = ()) -> tuple[str, list[Redaction]]:
    """Return the scrubbed text and the redactions, with positions in the SCRUBBED text."""
    spans = _merge(_known_spans(text, list(names), list(dates), list(lots), list(addresses))
                   + _pattern_spans(text))
    out, red, pos = [], [], 0
    for s in spans:
        out.append(text[pos:s.start])
        start = sum(len(x) for x in out)
        out.append(s.replacement)
        red.append(Redaction(s.kind, start, start + len(s.replacement), s.replacement))
        pos = s.end
    out.append(text[pos:])
    return "".join(out), red


# --- coarse context ----------------------------------------------------------

def months_between(a: dt.date, b: dt.date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month) - (1 if b.day < a.day else 0)


def relative(d: dt.date, today: dt.date) -> str:
    m = months_between(d, today)
    if m < 0:
        return "in the future"
    if m < 1:
        return "less than a month ago"
    if m < 24:
        return f"about {m} month{'s' if m != 1 else ''} ago"
    return f"about {m // 12} years ago"


def coarse_context(facts: PatientFacts, canton: str | None, today: dt.date) -> str:
    """Written by the app from session facts, never typed. Nothing identifying."""
    parts = []
    if facts.age is not None:
        parts.append(f"age {age_band(facts.age)}")
    if canton:
        parts.append(f"pharmacy canton {canton}")
    by_vaccine: dict[str, list[dt.date]] = {}
    for h in facts.history:
        if h.vaccine is not None:
            by_vaccine.setdefault(h.vaccine.value, [])
            if h.date:
                by_vaccine[h.vaccine.value].append(h.date)
    for v, dates in sorted(by_vaccine.items()):
        n = len(dates) or 1
        last = f", last {relative(max(dates), today)}" if dates else ""
        parts.append(f"{v.replace('_', ' ')}: {n} dose{'s' if n != 1 else ''} documented{last}")
    return "; ".join(parts)
