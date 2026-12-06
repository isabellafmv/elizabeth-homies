"""Vaccine text as read from the booklet -> normalised vaccine code, with a match score.

Order of attempts (score in brackets):
  1. exact name from products.csv, as a whole word; brand beats generic, longer beats shorter (1.0)
  2. DTP-family shorthand parser: "DiTePer + Polio", "DTPa-IPV", "dT", "Td" ... (0.9)
  3. fuzzy match against brand names, e.g. "Dukor..." -> Dukoral (similarity x 0.9, always review)
  4. nothing -> unknown (0.0)
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name):
    return list(csv.DictReader(open(HERE / name, encoding="utf-8")))


PRODUCTS = _load("products.csv")
CODES = {r["code"]: r for r in _load("vaccine_codes.csv")}

# Which case_vaccine each printed booklet section is meant for ("other" accepts anything).
SECTION_EXPECTS = {
    "dtp_polio": {"dtp_booster"},
    "tbe": {"tbe"},
    "influenza": {"influenza"},
    "mmr": {"other"},  # MMR / MMRV are case_vaccine "other"
}
SECTION_EXPECTS_CODES = {"mmr": {"MMR", "MMRV"}}
# Codes that also belong on a section's page: oral polio on the polio page ("Kinderlähmung").
SECTION_ALSO = {"dtp_polio": {"OPV"}}


@dataclass
class Match:
    code: str | None
    product: str | None
    method: str                  # exact | shorthand | fuzzy | none
    score: float                 # 0..1, how sure the text -> code mapping is
    matched: str | None = None   # the alias / token that matched
    notes: list[str] = field(default_factory=list)

    @property
    def case_vaccine(self) -> str | None:
        return CODES[self.code]["case_vaccine"] if self.code else None

    @property
    def live(self) -> bool | None:
        return {"yes": True, "no": False}.get(CODES[self.code]["live"]) if self.code else None


def normalise(text: str) -> str:
    t = text.lower().replace("®", " ").replace("™", " ").replace("*", " ")
    t = re.sub(r"[,;:()\[\]/]", " ", t)
    t = re.sub(r"(?<!\d)\.(?!\d)", " ", t)       # drop dots that are not inside numbers
    return re.sub(r"\s+", " ", t).strip()


def _exact(norm: str) -> Match | None:
    hits = []
    for r in PRODUCTS:
        a = r["alias"]
        if re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", norm):
            hits.append(r)
    if not hits:
        return None
    hits.sort(key=lambda r: (r["kind"] == "brand", len(r["alias"])), reverse=True)
    hits = _combine_mmr(hits)
    best = hits[0]
    m = Match(best["code"], best["product"] or None, "exact", 1.0, best["alias"])
    if best["note"]:
        m.notes.append(best["note"])
    # Two names in the text pointing to different vaccines -> lower the score.
    others = {h["code"] for h in hits} - {best["code"]}
    if others and not all(CODES[o]["case_vaccine"] == m.case_vaccine for o in others):
        m.score = 0.6
        m.notes.append(f"conflicting names in text: {sorted(others)}")
    return m


def _antigens(code: str) -> set[str]:
    return set(CODES[code]["antigens"].split(";"))


MMR_PARTS = {"Measles", "Mumps", "Rubella"}


def _combine_mmr(hits: list[dict]) -> list[dict]:
    """'Masern Mumps Röteln' or 'MMR (Masern)' is one MMR dose, not a single measles shot.
    A single-antigen name wins only when it stands alone."""
    codes = [h["code"] for h in hits]
    if codes[0] not in MMR_PARTS:
        return hits
    combo = [h for h in hits if h["code"] in {"MMR", "MMRV"}]
    if combo:
        return combo + [h for h in hits if h not in combo]
    if len(set(codes) & MMR_PARTS) > 1:
        names = " ".join(h["alias"] for h in hits if h["code"] in MMR_PARTS)
        mmr = {"alias": names, "product": "", "code": "MMR", "kind": "generic",
               "note": "measles / mumps / rubella named together: read as MMR, confirm"}
        return [mmr] + hits
    return hits


# Shorthand tokens, longest first. Case matters only for d (adult dose) vs D (child dose).
_SH = [("polio", "polio"), ("hepb", "hbv"), ("ipv", "polio"), ("pol", "polio"), ("hbv", "hbv"), ("hib", "hib"),
       ("per", "p"), ("pa", "pa"), ("ap", "pa"), ("di", "D"), ("te", "t"), ("d", None), ("t", "t"), ("p", "p")]
# "ap" = acellular pertussis in the English order (DTaP, Tdap)


# Common misreads of handwritten "Polio" (l read as t / 1 / i).
MISREADS = [(re.compile(r"po[t1i]io", re.I), "polio")]


def _parse_shorthand(chunk: str) -> set[str] | None:
    for pat, rep in MISREADS:
        chunk = pat.sub(rep, chunk)
    s = re.sub(r"[\s+\-./]", "", chunk)
    if not s or len(s) > 20:
        return None
    out, i = set(), 0
    while i < len(s):
        for tok, ant in _SH:
            if s[i:i + len(tok)].lower() == tok:
                if tok == "d":
                    ant = "d" if s[i] == "d" else "D"
                out.add(ant)
                i += len(tok)
                break
        else:
            return None
    return out if out & {"D", "d", "t", "polio"} else None


FILLER = {"rappel", "booster", "auffrischung", "lt", "pat", "laut", "reise", "recopié", "recopie",
          "dose", "ch", "lot", "und", "et", "+"}


# Maker and toxoid brand words next to the shorthand in older booklets ("DiTePer Anatoxal
# Berna", "Di-Te-Anatoxal"): they name no antigen, the Di/Te/Per letters do.
MAKER_WORDS = re.compile(r"(?<![a-zà-ÿ])(anatoxal|berna)(?![a-zà-ÿ])", re.I)


def _shorthand(text: str) -> Match | None:
    """Whole string first ("DiTePer+Polio"); else union of the words that parse ("DiTe Per Polio")."""
    chunk = text
    text = MAKER_WORDS.sub(" ", text)
    a, partial = _parse_shorthand(text), []
    if not a:
        a = set()
        for w in re.split(r"[\s+]+", text):
            wa = _parse_shorthand(w) if w else None
            if wa:
                a |= wa
            elif w and re.sub(r"[^a-zà-ÿ]", "", w.lower()) not in FILLER and not re.fullmatch(r"[\d./()\-]*", w):
                partial.append(w)
        if not a:
            return None
    code = _code_from_antigens(a, text)
    if partial:
        return Match(code, None, "shorthand", 0.6, chunk,
                     [f"partial shorthand: could not read {partial} -- antigens may be missing"])
    return Match(code, None, "shorthand", 0.95, chunk)


def _code_from_antigens(a: set[str], chunk: str = "") -> str:
    """Shorthand antigen set -> vaccine code (D = child dose, d = adult dose)."""
    has_d, adult = bool(a & {"D", "d"}), "d" in a and "D" not in a
    has_t, has_p, has_pol = "t" in a, bool(a & {"p", "pa"}), "polio" in a
    if not has_t and not has_d and has_pol:
        code = "IPV"
    elif has_t and not has_d and not has_p:
        code = "T"
    elif "hib" in a:
        code = "DTPa-IPV-Hib-HBV" if "hbv" in a else "DTPa-IPV-Hib"
    elif adult or (chunk.strip().lower() == "td"):           # "Td" = adult dT (fr / older de)
        code = {(False, False): "dT", (False, True): "dT-IPV",
                (True, False): "dTpa", (True, True): "dTpa-IPV"}[(has_p, has_pol)]
    else:
        if has_p and has_pol:
            code = "DTPa-IPV" if "pa" in a else "DTP-IPV"
        elif has_p:
            code = "DTP"
        else:
            code = "DT-IPV" if has_pol else "DT"
    return code


# Disease columns ticked with a cross (German children's booklets, WHO certificates).
COLUMN_ANTIGENS = [  # header pattern -> shorthand antigen (combined into one DTP-type code)
    (r"tetan|tétan", "t"), (r"diphth", "D"), (r"pertuss|keuchhust|coqueluche", "pa"),
    (r"polio", "polio"), (r"\bhib\b|haemophil", "hib"), (r"hepatitis b|hépatite b", "hbv"),
]
COLUMN_CODES = [  # header pattern -> stand-alone vaccine code
    (r"pneumo", "PCV"), (r"masern|rougeole|mumps|röteln|rubéole|\bmmr\b", "MMR"),
    (r"varizell|varicell|windpocken", "VZV"), (r"meningo", "Men"), (r"rotavir", "Rotavirus"),
    (r"influenza|grippe", "Influenza"), (r"hepatitis a|hépatite a", "HepA"),
    (r"fsme|frühsommer|encéphalite", "TBE"), (r"\bhpv\b|papillom", "HPV9"),
    (r"tuberkul|tubercul|\bbcg\b", "BCG"), (r"(?<!wind)pocken|variole|smallpox", "Smallpox"),
]


def match_columns(headers: list[str] | None) -> Match:
    """Headers of the columns ticked in one row -> one vaccine code. A cross shows the
    disease, not the product: always a generic code, always to be confirmed."""
    a, codes, unknown = set(), set(), []
    for h in headers or []:
        hl = h.lower()
        hits = [ant for pat, ant in COLUMN_ANTIGENS if re.search(pat, hl)]
        if hits:
            a.update(hits)
            continue
        c = next((c for pat, c in COLUMN_CODES if re.search(pat, hl)), None)
        (codes.add(c) if c else unknown.append(h))
    if a and "hbv" in a and len(a) == 1:
        a, codes = set(), codes | {"HepB"}
    if a and a <= {"hib"}:
        a, codes = set(), codes | {"Hib"}
    if a:
        codes.add(_code_from_antigens(a))
    if len(codes) != 1:
        why = "no ticked column recognised" if not codes else f"ticks for different vaccines: {sorted(codes)}"
        return Match(None, None, "none", 0.0, ", ".join(headers or []), [why])
    note = ["vaccine from ticked columns: confirm"] + ([f"unknown columns {unknown}"] if unknown else [])
    if "Men" in codes:
        note.append("meningococcal type not stated")
    return Match(codes.pop(), None, "columns", 0.8, ", ".join(headers), note)


def _fuzzy(norm: str) -> Match | None:
    # Filler words ("booster") are not names: "booster" must not match "boostrix".
    words = [w for w in re.findall(r"[a-zà-ÿ0-9\-]+", norm) if w not in FILLER]
    grams = words + [" ".join(p) for p in zip(words, words[1:])]
    best: dict[str, tuple] = {}            # code -> (score, row, gram)
    for r in PRODUCTS:
        # Brands, and generic names long enough not to match by chance ("Pneumococc",
        # "Vaccinella"). A fuzzy match is always sent to review (build_entry).
        if len(r["alias"]) < (5 if r["kind"] == "brand" else 7):
            continue
        for g in grams:
            if len(g) < 4:
                continue
            s = SequenceMatcher(None, g, r["alias"]).ratio()
            # Truncated handwriting ("Dukor..") -> also compare against the alias prefix.
            if r["alias"].startswith(g) and len(g) >= 4:
                s = max(s, 0.85)
            if s > best.get(r["code"], (0.0,))[0]:
                best[r["code"]] = (s, r, g)
    ranked = sorted(best.values(), key=lambda b: b[0], reverse=True)
    if not ranked or ranked[0][0] < 0.75:
        return None
    # Two different vaccines fit about equally ("Hepatitis" -> A or B?): no guess.
    if len(ranked) > 1 and ranked[1][0] >= ranked[0][0] - 0.02:
        return None
    s, r, g = ranked[0]
    return Match(r["code"], r["product"] or None, "fuzzy", round(s * 0.9, 2), g,
                 [f"fuzzy: '{g}' looks like '{r['alias']}' -- confirm"])


def match(text: str | None, section: str | None = None) -> Match:
    if not text or not text.strip():
        return Match(None, None, "none", 0.0, notes=["empty"])
    norm = normalise(text)
    m = _exact(norm)
    if m and m.code:
        # 'DTaP-IPV-Hib-HepB' names 'Hib' as a word, but the shorthand covers more antigens.
        sh = _shorthand(text)
        if sh and sh.code and sh.score >= 0.95 and _antigens(m.code) < _antigens(sh.code):
            m = sh
    m = m or _shorthand(text) or _fuzzy(norm) or Match(None, None, "none", 0.0, notes=["no match"])
    if m.code and section in SECTION_EXPECTS:
        ok = (m.code in SECTION_EXPECTS_CODES[section]) if section in SECTION_EXPECTS_CODES \
            else m.case_vaccine in SECTION_EXPECTS[section]
        if not ok and m.code not in SECTION_ALSO.get(section, set()):
            m.notes.append(f"section_mismatch: {m.code} written in '{section}' section")
    return m


if __name__ == "__main__":
    import sys
    for t in sys.argv[1:]:
        print(t, "->", match(t))
