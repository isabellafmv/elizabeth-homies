"""Co-administration notes are reported only for sourced pairs whose vaccines
are both due now. Runs without the data pack."""
from contracts.models import Vaccine, VaccineAnswer
from engine.coadmin import coadministration


def answer(v, status):
    return VaccineAnswer(vaccine=v, status=status)


def test_pair_reported_when_both_due():
    notes = coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.herpes_zoster, "catch_up")])
    assert [n.vaccines for n in notes] == [[Vaccine.influenza, Vaccine.herpes_zoster]]
    assert notes[0].outcome == "same_visit_ok" and notes[0].citations


def test_no_note_when_one_not_due():
    assert coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.herpes_zoster, "not_due")]) == []


def test_unlisted_pair_not_reported():
    # dT + flu is not named by a source: no note, the UI says 'check the product information'.
    assert coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.dtp, "booster_due")]) == []
