"""The scrubber and the coarse context: nothing identifying may leave the pharmacy.
Uses the personal details of the five (fictional) booklets B1-B5 of the data pack.
Runs without the data pack."""
import datetime as dt

import pytest

from assistant.scrub import age_band, coarse_context, lots_from_history, scrub
from contracts.models import HistoryEntry, PatientFacts, Vaccine

BOOKLETS = {
    "B1": dict(name="Laura Meier", born=dt.date(1992, 3, 14), street="Hardstrasse 117",
               town="8003 Zürich", lot="AC37B514BA", dose=dt.date(2017, 5, 22)),
    "B2": dict(name="Pierre-Alain Rochat", born=dt.date(1959, 8, 2), street="Rue de la Côte 52",
               town="2000 Neuchâtel", lot="4402312C", dose=dt.date(2004, 9, 7)),
    "B3": dict(name="Margrit Zbinden-Gerber", born=dt.date(1948, 6, 11), street="Scheibenstrasse 33",
               town="3014 Bern", lot="E0291-1", dose=dt.date(2010, 3, 16)),
    "B4": dict(name="Daniel Furrer", born=dt.date(1981, 1, 23), street="Furkastrasse 64",
               town="3900 Brig", lot="AC20B027AB", dose=dt.date(2006, 9, 14)),
    "B5": dict(name="Léa Morand", born=dt.date(2007, 9, 30), street="Chemin de Montelly 11",
               town="1007 Lausanne", lot="AC37B781AD", dose=dt.date(2019, 6, 4)),
}


def leaks(text: str, b: dict) -> list[str]:
    parts = [p for p in b["name"].replace("-", " ").split() if len(p) >= 3]
    secrets = [*parts, b["born"].strftime("%d.%m.%Y"), b["lot"], b["street"], b["town"],
               b["dose"].strftime("%d.%m.%Y")]
    return [s for s in secrets if s.lower() in text.lower()]


def question(b: dict) -> str:
    d = b["dose"]
    return (f"{b['name']}, geb. {b['born']:%d.%m.%Y}, {b['street']}, {b['town']}. "
            f"Letzte Dosis {d:%d.%m.%Y}, Lot {b['lot']}. Was sind die Nebenwirkungen?")


@pytest.mark.parametrize("bid", BOOKLETS)
def test_booklet_details_removed_with_session_values(bid):
    b = BOOKLETS[bid]
    out, _ = scrub(question(b), names=[b["name"]], dates=[b["born"], b["dose"]], lots=[b["lot"]])
    assert not leaks(out, b), out
    assert "Nebenwirkungen" in out  # the question itself survives


@pytest.mark.parametrize("bid", BOOKLETS)
def test_patterns_alone_catch_dates_lots_and_addresses(bid):
    """Even without session values, dates, lots and addresses go (names need the session)."""
    b = BOOKLETS[bid]
    out, _ = scrub(question(b))
    left = [s for s in leaks(out, b) if s not in b["name"]]
    assert not left, out


@pytest.mark.parametrize("bid", BOOKLETS)
def test_name_parts_and_casing(bid):
    b = BOOKLETS[bid]
    last = b["name"].split()[-1]
    out, _ = scrub(f"wie alt ist {last.upper()}? und {b['name'].split()[0].lower()}?", names=[b["name"]])
    assert not leaks(out, b), out


def test_known_date_in_short_and_other_formats():
    born = dt.date(1959, 8, 2)
    for typed in ("2.8.59", "02/08/1959", "1959-08-02", "2.8.1959"):
        out, _ = scrub(f"geboren {typed}", dates=[born])
        assert typed not in out and "[DATE]" in out, out


@pytest.mark.parametrize("text,kind", [
    ("AHV 756.1234.5678.97", "AHV"), ("Tel 079 123 45 67", "PHONE"), ("+41 79 123 45 67", "PHONE"),
    ("lea.morand@example.ch", "EMAIL"), ("Karte 80756 01234 56789 01234", "NUMBER"),
    ("am 16. März 2010", "DATE"), ("le 4 juin 2019", "DATE"), ("Frau Gerber", "NAME"),
    ("Mme Jaquier-Pittet", "NAME"), ("Ch.-B. X91827", "LOT"),
])
def test_patterns(text, kind):
    _, red = scrub(text)
    assert kind in {r.kind for r in red}, (text, red)


def test_vaccine_codes_are_not_lots():
    out, _ = scrub("PCV20 oder PPV23 nach COVID-19?")
    assert out == "PCV20 oder PPV23 nach COVID-19?"


def test_exact_age_becomes_a_band():
    out, _ = scrub("Patientin, 67 Jahre, und ein 81-year-old")
    assert "67" not in out and "[AGE 65–69]" in out and "[AGE 80–84]" in out


def test_redaction_positions_point_at_placeholders():
    out, red = scrub("Laura Meier, 14.03.1992", names=["Laura Meier"])
    for r in red:
        assert out[r.start:r.end].startswith("[")


def test_lots_read_from_history_raw_text():
    facts = PatientFacts(history=[HistoryEntry(vaccine=Vaccine.dtp, raw_text="Boostrix dTpa Lot: AC37B514BA")])
    assert lots_from_history(facts) == ["AC37B514BA"]


def test_coarse_context_has_no_exact_dates_or_products():
    facts = PatientFacts(age=67, history=[
        HistoryEntry(vaccine=Vaccine.herpes_zoster, product="Shingrix", date=dt.date(2026, 10, 15), dose_no=1),
        HistoryEntry(vaccine=Vaccine.dtp, product="Td-pur", date=dt.date(2004, 9, 7)),
    ])
    ctx = coarse_context(facts, "NE", dt.date(2026, 12, 5))
    assert "age 65–69" in ctx and "pharmacy canton NE" in ctx
    assert "herpes zoster: 1 dose documented, last about 1 month ago" in ctx
    assert "about 22 years ago" in ctx
    for secret in ("67", "2026", "15.10", "Shingrix", "Td-pur", "2004"):
        assert secret not in ctx, ctx


def test_age_band():
    assert age_band(65) == "65–69" and age_band(19) == "15–19"
