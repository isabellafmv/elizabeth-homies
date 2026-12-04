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
    entries = get_reader("mock").read([])
    assert entries and entries[0].vaccine == Vaccine.herpes_zoster
