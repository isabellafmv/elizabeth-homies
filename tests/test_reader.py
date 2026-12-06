import datetime as dt

from contracts.models import Vaccine
from reader.normalize import parse_date, vaccine_for_product
from reader.registry import get_reader

TODAY = dt.date(2026, 12, 5)


def test_parse_booklet_dates():
    assert parse_date("3.4.15", TODAY) == dt.date(2015, 4, 3)
    assert parse_date("19/1/16", TODAY) == dt.date(2016, 1, 19)
    assert parse_date("15.10.2026", TODAY) == dt.date(2026, 10, 15)
    assert parse_date("7.9.59", TODAY) == dt.date(1959, 9, 7)
    assert parse_date("31.2.20", TODAY) is None
    assert parse_date("illegible", TODAY) is None


def test_product_map():
    assert vaccine_for_product("Shingrix") == Vaccine.herpes_zoster
    assert vaccine_for_product("MMR-II") is None


def test_mock_reader_returns_history():
    read = get_reader("mock").read([])
    assert read.entries and read.entries[0].vaccine == Vaccine.herpes_zoster


# ---- Local reader output -> contract (reader/booklet_map.py, Dominik/booklet_reader/output.md §3)
# On the recorded outputs in Dominik/booklet_reader/samples/outputs/ (fictional booklets).

import json  # noqa: E402

import pytest  # noqa: E402

from reader.adapters.samples import SAMPLES, SamplesReader  # noqa: E402
from reader.booklet_map import entry, to_person  # noqa: E402


def _sample(name):
    return json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def _by_code(read, code):
    return [e for e in read.entries if e.vaccine_code == code]


def test_b2_sample_maps_like_output_md():
    read = SamplesReader("B2").read([])
    tet = _by_code(read, "T")[0]  # "1977 | rappel Tétanos (recopié)": year only, copied
    assert tet.vaccine == Vaccine.dtp and tet.date is None
    assert {"copied_entry", "year_only", "review_date"} <= set(tet.flags)  # the date is doubted
    assert "no_stamp" not in tet.flags  # info only: would block the row for nothing
    dts = _by_code(read, "dT")
    assert [e.date for e in dts] == [dt.date(1984, 5, 14), dt.date(2004, 9, 7)]
    assert all(e.flags == [] and e.origin == "booklet" and not e.confirmed for e in dts)
    assert dts[0].raw_text == "14.5.84 | Td"
    covid = _by_code(read, "COVID-19")[0]  # Spikevax on the influenza page
    assert covid.vaccine == Vaccine.covid19 and "wrong_page" in covid.flags
    hz = _by_code(read, "HZ-recombinant")[0]  # "1re dose"
    assert hz.vaccine == Vaccine.herpes_zoster and hz.dose_no == 1 and hz.flags == []
    assert hz.product == "Shingrix"


def test_vaccines_outside_the_eight_are_dropped_unidentified_kept():
    raw = _sample("B1")
    codes = [e["vaccine_code"] for e in raw["entries"]]
    assert "MMR" in codes and "HepB" in codes and None in codes
    read = SamplesReader("B1").read([])
    kept = [e.vaccine_code for e in read.entries]
    assert "MMR" not in kept and "HepB" not in kept
    unknown = [e for e in read.entries if e.vaccine_code is None]
    assert unknown and all(e.vaccine is None and "unknown_product" in e.flags for e in unknown)


def test_confidence_is_lowest_of_date_and_vaccine_and_review_flags():
    """The flag names the doubted field, so the pharmacist knows what to check."""
    row = {"vaccine_code": "dTpa", "date_iso": "2020-03-01", "date_precision": "day",
           "date_raw": "1.3.20", "vaccine_raw": "Boostrix", "flags": [],
           "confidence": {"date": {"score": 0.97, "needs_review": False},
                          "vaccine": {"score": 0.85, "needs_review": True}}}
    h = entry(row)
    assert h.confidence == 0.85 and h.flags == ["review_vaccine"] and h.date == dt.date(2020, 3, 1)
    row["confidence"]["date"]["needs_review"] = True
    assert entry(row).flags == ["review_date", "review_vaccine"]
    del row["confidence"]["vaccine"]
    assert entry(row).confidence == 0.0  # missing score counts as not read
    row.update(date_precision="month", date_iso="2020-03-01")
    assert entry(row).date is None  # only a full day counts as a date


def test_struck_through_date_shows_both_and_waits():
    """Synthetic booklet 22: "06.05.2023" struck through, "08.05.2023" written below. The
    reader (extract.mark_corrected) flags the row "corrected" and needs_review, keeps the
    whole cell in date_raw and the old date in crossed_out; the confirm screen shows both
    dates, the old one struck through. Both fields reach the contract as review flags."""
    from engine.facts import usable
    row = {"vaccine_code": "PCV13", "date_iso": "2023-05-08", "date_precision": "day",
           "date_raw": "06.05.2023 08.05.2023", "vaccine_raw": "Pneumococcal Prevenar 13",
           "crossed_out": "06.05.2023", "flags": ["corrected"],
           "confidence": {"date": {"score": 1.0, "needs_review": True},
                          "vaccine": {"score": 1.0, "needs_review": True}}}
    h = entry(row)
    struck = "".join(c + "̶" for c in "06.05.2023")
    assert h.raw_text == f"{struck} 08.05.2023 | Pneumococcal Prevenar 13"
    assert h.flags == ["review_date", "review_vaccine"] and h.date == dt.date(2023, 5, 8)
    assert not usable(h)
    # The row held the crossed-out date: the reader cleared it, the pharmacist picks.
    old = entry({**row, "date_iso": None, "date_precision": "unreadable"})
    assert old.date is None and not usable(old.model_copy(update={"confirmed": True}))


def test_person_is_birth_date_and_sex_only():
    p = to_person(_sample("B2")["patient"])
    assert p.birth_date == dt.date(1959, 8, 2) and p.sex == "m" and p.confidence == 1.0
    assert set(p.model_dump()) == {"birth_date", "sex", "confidence", "raw_text", "flags"}
    doubtful = to_person(_sample("B3")["patient"])  # sex read with low confidence
    assert "needs_review" in doubtful.flags
    assert to_person(None) is None
    assert to_person({"date_of_birth": None, "sex": "unknown"}) is None


@pytest.mark.parametrize("name", sorted(p.stem for p in SAMPLES.glob("*.json")))
def test_every_doubtful_row_waits_for_the_pharmacist(name):
    """Every row the reader doubts (needs_review or a blocking flag) must not count
    in the engine until confirmed, on every recorded sample."""
    from engine.facts import usable
    raw = [e for e in _sample(name)["entries"] if entry(e) is not None]
    read = SamplesReader(name).read([])
    assert len(raw) == len(read.entries)
    for r, h in zip(raw, read.entries):
        conf = r.get("confidence") or {}
        doubtful = any((conf.get(f) or {}).get("needs_review") for f in ("date", "vaccine")) or \
            any(f not in ("no_stamp", "dose_number_noted") for f in r.get("flags") or [])
        if doubtful:
            assert not usable(h), (name, h.raw_text)
            assert usable(h.model_copy(update={"confirmed": True})) == (h.date is not None)


@pytest.mark.parametrize("name", sorted(p.stem for p in SAMPLES.glob("*.json")))
def test_every_row_says_where_it_sits_in_the_booklet(name):
    """The booklet view needs the reader's position of every row: photo, page, row and
    section exactly as read, with the page on that photo (2*photo+1 left, +2 right)."""
    raw = [e for e in _sample(name)["entries"] if entry(e) is not None]
    read = SamplesReader(name).read([])
    for r, h in zip(raw, read.entries):
        assert (h.photo, h.page, h.row) == (r["photo"], r["page"], r["row"]), (name, h.raw_text)
        assert h.section == r["section"]
        assert h.page in (2 * h.photo + 1, 2 * h.photo + 2)


def test_position_fields_are_optional_and_checked():
    """A reader without positions still works; nonsense positions become unknown."""
    base = {"vaccine_code": "dT", "date_iso": "2020-01-02", "date_precision": "day"}
    assert entry(base) is not None and entry(base).row is None
    odd = entry({**base, "photo": "x", "page": True, "row": -1, "section": "travel"})
    assert (odd.photo, odd.page, odd.row, odd.section) == (None, None, None, None)


def test_samples_reader_by_registry(monkeypatch):
    monkeypatch.setenv("READER_SAMPLE", "B4")
    assert get_reader("samples").read([]).person.birth_date == dt.date(1981, 1, 23)
    with pytest.raises(ValueError):
        SamplesReader("nope")


def test_local_reader_maps_the_readers_own_booklet_model(monkeypatch):
    """LocalReader wiring without Ollama: the reader's extract() returns a schema.Booklet
    (Dominik's pydantic model); the adapter must map it exactly like the recorded sample."""
    import importlib
    import sys

    from reader.adapters import local
    from reader.booklet_map import READER_DIR
    monkeypatch.syspath_prepend(str(READER_DIR))
    monkeypatch.setenv("OLLAMA_URL", "http://localhost:11434")  # restored after the test
    schema = importlib.import_module("schema")  # Dominik/booklet_reader/schema.py: pydantic only
    seen = {}

    def fake_extract(images, booklet_id):
        seen.update(images=images, booklet_id=booklet_id)
        return schema.Booklet(**_sample("B2"))

    monkeypatch.setattr(local, "_extract", lambda: fake_extract)
    read = local.LocalReader().read([b"photo-1", b"photo-2"])
    assert seen == {"images": [b"photo-1", b"photo-2"], "booklet_id": "upload"}
    assert read == SamplesReader("B2").read([])
    sys.modules.pop("schema", None)


def test_field_whose_checks_all_agree_needs_no_review():
    """Dominik/booklet_reader/extract.py trust_agreeing_checks: the model was unsure (0.6 to
    0.9) but the field's only note is its agreeing check (second reading of the date, exact
    vaccine name). On 39 labelled booklets this removed a third of the false alarms and
    hid no wrong value. Any other note or a review flag keeps the review."""
    pytest.importorskip("cv2")  # the local reader's image stack (pip install -e '.[reader-local]')
    import sys
    sys.path.insert(0, str(SAMPLES.parents[1]))
    from extract import trust_agreeing_checks
    from schema import Entry
    from engine.facts import usable

    def row(date_notes, vac_notes, date_score=0.7, vac_score=0.65, flags=()):
        return Entry.model_validate({
            "photo": 0, "page": 3, "row": 1, "section": "influenza", "date_raw": "21.10.2024",
            "date_iso": "2024-10-21", "date_precision": "day", "source": "sticker",
            "vaccine_raw": "Vaxigrip Tetra", "product": "Vaxigrip Tetra", "vaccine_code": "Influenza",
            "flags": list(flags),
            "confidence": {
                "date": {"p_model": date_score, "p_check": 1.0, "score": date_score,
                         "needs_review": True, "notes": date_notes},
                "vaccine": {"p_model": vac_score, "p_check": 1.0, "score": vac_score,
                            "needs_review": True, "notes": vac_notes}}})

    e = row(["second reading agrees"], ["lookup: exact"])
    trust_agreeing_checks(e)
    assert not e.confidence["date"].needs_review and not e.confidence["vaccine"].needs_review
    assert e.confidence["date"].score == 0.91 and e.confidence["vaccine"].score == 0.878
    h = entry(e.model_dump(mode="json"))
    assert h.flags == [] and usable(h)  # counts without a click: above MIN_READ_CONFIDENCE

    for keep in (row(["no date of birth: dates not checked against birth", "second reading agrees"], ["lookup: exact"]),
                 row(["second reading agrees", "low-resolution photo (610x327 px): check the date"], ["lookup: exact"]),
                 row(["second reading agrees"], ["lookup: exact"], flags=["illegible"])):
        trust_agreeing_checks(keep)
        assert keep.confidence["date"].needs_review
    low = row(["second reading agrees"], ["lookup: fuzzy"], date_score=0.55, vac_score=0.7)
    trust_agreeing_checks(low)
    assert low.confidence["date"].needs_review and low.confidence["vaccine"].needs_review


# ---- Other layouts: a cover page, then a three-page fold-out (older Swiss "Impfausweis", J1)

def _row(date_, vac, brand=None, lot=None):
    return {"date_as_written": date_, "vaccine_as_written": vac, "brand": brand, "source": "handwritten",
            "lot": lot, "sticker_expiry": None, "dose_note": None, "stamp": "stamp", "unreadable": [],
            "ticked_columns": []}


def _fake_model(answers):
    """call_model stand-in: portrait photo = the cover, landscape = the opened booklet.
    answers[(kind, prompt)] -> the model's JSON answer."""
    import cv2
    import numpy as np

    def call(image, model, prompt=None, fmt=None):
        import extract
        h, w = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR).shape[:2]
        kind = "cover" if h > w else "open"
        key = {extract.PATIENT_PROMPT: "patient", extract.DATES_PROMPT: "dates"}.get(prompt, "main")
        return json.dumps(answers[(kind, key)]), []
    return call


def _photo(w, h):
    import cv2
    import numpy as np
    return cv2.imencode(".jpg", np.full((h, w, 3), 200, np.uint8))[1].tobytes()


def test_cover_then_three_page_foldout(monkeypatch):
    """Dominik/booklet_reader/extract.py on the J1 layout, model answers recorded (no Ollama):
    the cover is one page, the fold-out three (pages 2-4, upload order); several tables on a
    page; the tuberculin skin test (Moro) on the BCG page is not a vaccination, and is not
    reported as a skipped row either; Berna's old names (Anatoxal, Poloral) are read."""
    pytest.importorskip("cv2")
    import sys
    sys.path.insert(0, str(SAMPLES.parents[1]))
    import extract
    rows3 = [_row("14.7.61", "DiTePer Anatoxal", "Berna"), _row("2.9.61", "DiTePer Anatoxal Berna"),
             _row("16.11.61", "DiTePer Anatoxal Berna"), _row("25.5.63", "DiTe Anatoxal Berna"),
             _row("31.3.75", "MMR II"), _row("18.6.04", "Boostrix", lot="AC37B046AB"),
             _row("12.3.12", "FSME-Immun", lot="VNR1L06A")]
    answers = {
        ("cover", "main"): {"pages": [{"page_number": None, "section_title": "Impfausweis", "rows": []}]},
        ("cover", "dates"): {"pages": [{"rows": [{"date_cell": "10. 4. 1961", "date_struck_through": False,
                                                   "date_as_written": "10. 4. 1961", "vaccine_first_word": ""}]}]},
        ("cover", "patient"): {"found": True, "Name": "SPICHER", "Vorname": "Monika", "Geburtsdatum": "10. 4. 1961",
                               "Geschlecht": None, "Adresse_Strasse": "Dorfstrasse 18",
                               "Adresse_PLZ_Ort": "1712 Tafers", "Allergien": None},
        ("open", "patient"): {"found": False, **{k: None for k in extract.PATIENT_KEYS.values()}},
        ("open", "main"): {"pages": [
            {"page_number": 2, "section_title": "Impfung gegen Kinderlähmung - Vaccination antipoliomyélitique",
             "rows": [_row("14.7.61", "Poloral Trivalent"), _row("16.11.61", "Poloral Trivalent")]},
            {"page_number": 3, "section_title": "Andere, einfache oder kombinierte Impfungen (Diphtherie, "
                                                "Keuchhusten, Starrkrampf, Typhus usw.)", "rows": rows3},
            {"page_number": 4, "section_title": "Tuberkulinproben - Tests tuberculiniques",
             "rows": [_row("23.02.68", "MORO 1'000'000", "BCG Freiburg"), _row("16.4..61", "BCG Berna")]}]},
        ("open", "dates"): {"pages": [
            {"rows": [{"date_cell": d, "date_struck_through": False, "date_as_written": d,
                       "vaccine_first_word": "Poloral"} for d in ("14.7.61", "16.11.61")]},
            {"rows": [{"date_cell": r["date_as_written"], "date_struck_through": False,
                       "date_as_written": r["date_as_written"], "vaccine_first_word": r["vaccine_as_written"].split()[0]}
                      for r in rows3]},
            {"rows": [{"date_cell": "23.02.68", "date_struck_through": False, "date_as_written": "23.02.68",
                       "vaccine_first_word": "MORO"},
                      {"date_cell": "16.4..61", "date_struck_through": False, "date_as_written": "16.4..61",
                       "vaccine_first_word": "BCG"}]}]},
    }
    monkeypatch.setattr(extract, "call_model", _fake_model(answers))
    b = extract.extract([_photo(1200, 1600), _photo(2000, 1200)], "J1")

    assert b.patient.date_of_birth == dt.date(1961, 4, 10) and b.patient.canton == "FR"
    got = [(e.photo, e.page, e.date_iso.isoformat() if e.date_iso else None, e.vaccine_code) for e in b.entries]
    assert got == [
        (1, 2, "1961-07-14", "OPV"), (1, 2, "1961-11-16", "OPV"),
        (1, 3, "1961-07-14", "DTP"), (1, 3, "1961-09-02", "DTP"), (1, 3, "1961-11-16", "DTP"),
        (1, 3, "1963-05-25", "DT"), (1, 3, "1975-03-31", "MMR"), (1, 3, "2004-06-18", "dTpa"),
        (1, 3, "2012-03-12", "TBE"),
        (1, 4, "1961-04-16", "BCG"),   # the Moro test of 23.02.68 is gone, not a "skipped row"
    ]
    by_page = {e.page: e.section.value for e in b.entries}
    assert by_page == {2: "dtp_polio", 3: "other", 4: "other"}  # "Andere ... (Diphtherie ...)" is "other"
    assert not any(e.flags for e in b.entries if e.vaccine_code in {"OPV", "MMR", "TBE"})  # no section_mismatch


def test_two_page_photos_keep_their_page_numbers(monkeypatch):
    """The ordinary layout is unchanged: two pages per photo, the personal-data page left on
    photo 1 -> pages 1-2, 3-4; a row the date pass alone sees lands on its own page."""
    pytest.importorskip("cv2")
    import sys
    sys.path.insert(0, str(SAMPLES.parents[1]))
    import extract
    two = {"pages": [{"page_number": None, "section_title": "Diphtherie Tetanus Pertussis Polio",
                      "rows": [_row("16.6.92", "DiTePer + Polio")]},
                     {"page_number": None, "section_title": "FSME", "rows": [_row("12.4.99", "FSME-Immun")]}]}
    dates_two = {"pages": [{"rows": [{"date_cell": "16.6.92", "date_struck_through": False,
                                      "date_as_written": "16.6.92", "vaccine_first_word": "DiTePer"}]},
                           {"rows": [{"date_cell": d, "date_struck_through": False, "date_as_written": d,
                                      "vaccine_first_word": "FSME"} for d in ("12.4.99", "10.5.99")]}]}
    answers = {
        ("open", "main"): two, ("open", "dates"): dates_two,
        ("open", "patient"): {"found": True, "Name": "Meier", "Vorname": "Laura", "Geburtsdatum": "14.03.1992",
                              "Geschlecht": "w", "Adresse_Strasse": None, "Adresse_PLZ_Ort": "8003 Zürich",
                              "Allergien": None},
    }
    monkeypatch.setattr(extract, "call_model", _fake_model(answers))
    b = extract.extract([_photo(2000, 1200), _photo(2000, 1200)], "B")
    pages = [(e.photo, e.page, e.vaccine_code, "possibly_skipped" in [f.value for f in e.flags]) for e in b.entries]
    assert pages == [(0, 1, "DTP-IPV", False), (0, 2, "TBE", False), (0, 2, None, True),
                     (1, 3, "DTP-IPV", False), (1, 4, "TBE", False), (1, 4, None, True)]


def test_crop_to_the_booklet_only_when_it_clearly_pays_off():
    """extract.booklet_box: a booklet on a dark table is cropped (fewer image tokens, faster);
    a photo the booklet already fills, a uniform scan or a low-contrast photo stays as it is."""
    pytest.importorskip("cv2")
    import sys
    import numpy as np
    sys.path.insert(0, str(SAMPLES.parents[1]))
    from extract import booklet_box

    def scene(bg, paper, x0, y0, x1, y1, w=2000, h=1500):
        im = np.full((h, w, 3), bg, np.uint8)
        im[y0:y1, x0:x1] = paper
        im[y0 + 100:y0 + 110, x0 + 50:x1 - 50] = 40       # a line of writing on the paper
        return im

    box = booklet_box(scene(30, 210, 100, 500, 1900, 1450))   # J1 fold-out: lower half of the photo
    assert box is not None
    x0, y0, x1, y1 = box
    assert x0 <= 100 and y0 <= 500 and x1 >= 1900 and y1 >= 1450      # the whole booklet is kept
    assert (x1 - x0) * (y1 - y0) < 0.75 * 2000 * 1500
    assert booklet_box(scene(30, 210, 60, 60, 1940, 1440)) is None    # fills the photo: too little gained
    assert booklet_box(np.full((1500, 2000, 3), 220, np.uint8)) is None  # a scan: nothing around it
    assert booklet_box(scene(170, 200, 100, 500, 1900, 1450)) is None  # light table: not sure, no crop


def test_unreadable_lot_does_not_block_a_clean_date_and_vaccine():
    """The model says per field what it could not read: an unreadable lot (old handwritten
    booklets) sends the lot to review, not the date and vaccine; an unreadable date sends the
    date, and the row is flagged illegible (blocking) as before."""
    pytest.importorskip("cv2")
    import sys
    sys.path.insert(0, str(SAMPLES.parents[1]))
    import extract
    tc = extract.TokenConfidence("{}", [])
    dob = dt.date(1961, 4, 10)

    def build(**kw):
        return extract.build_entry({**_row("12.3.12", "FSME-Immun", lot="VNR1?06A"), **kw}, 0, 3, 1,
                                   extract.Section.other, ("pages", 0, "rows", 0), tc, dob)

    lot_only = build(unreadable=["lot"])
    assert "illegible" not in [f.value for f in lot_only.flags]
    assert not lot_only.confidence["date"].needs_review and not lot_only.confidence["vaccine"].needs_review
    assert lot_only.confidence["lot"].needs_review
    date_bad = build(date_as_written="12.3.1?", unreadable=["date"])
    assert "illegible" in [f.value for f in date_bad.flags]
    assert date_bad.confidence["date"].needs_review and not date_bad.confidence["vaccine"].needs_review
    old = build(illegible=True)   # the earlier answer format: both fields, as before
    assert old.confidence["date"].needs_review and old.confidence["vaccine"].needs_review


def test_fold_out_is_cut_into_pages_spreads_stay_whole():
    """extract.load_photos: a fold-out (three portrait pages side by side on a dark table) is cut
    at the folds into three images, each enlarged, all from uploaded photo 0; an open two-page
    booklet stays one image; a lone portrait page is read as exactly one page."""
    pytest.importorskip("cv2")
    import sys
    import cv2
    import numpy as np
    sys.path.insert(0, str(SAMPLES.parents[1]))
    from extract import load_photos

    def booklet(pages, page_w=560, page_h=800):
        im = np.full((page_h + 400, pages * page_w + 400, 3), 30, np.uint8)
        im[200:200 + page_h, 200:200 + pages * page_w] = 215
        for p in range(pages):                     # a ruled table on every page, none on the folds
            x0 = 200 + p * page_w + 50
            for y in range(300, 900, 40):
                im[y:y + 2, x0:x0 + page_w - 100] = 40
        return cv2.imencode(".jpg", im)[1].tobytes()

    fold = load_photos([booklet(3)])
    assert [(v.origin, v.single) for v in fold] == [(0, True)] * 3
    assert all(max(v.width, v.height) == 1600 for v in fold)
    spread = load_photos([booklet(2)])
    assert len(spread) == 1 and not spread[0].single
    cover = load_photos([booklet(1)])
    assert len(cover) == 1 and cover[0].single
