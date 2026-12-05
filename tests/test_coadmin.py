"""Co-administration notes for every pair of vaccines that are both due now: a
sourced pair gives its outcome, any other pair of non-live vaccines the general rule
(D01 p.43), anything else 'unknown'. Runs without the data pack."""
from contracts.models import Vaccine, VaccineAnswer
from engine import coadmin
from engine.coadmin import coadministration


def answer(v, status):
    return VaccineAnswer(vaccine=v, status=status)


def test_pair_reported_when_both_due():
    notes = coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.herpes_zoster, "catch_up")])
    assert [n.vaccines for n in notes] == [[Vaccine.influenza, Vaccine.herpes_zoster]]
    assert notes[0].outcome == "same_visit_ok" and notes[0].citations


def test_no_note_when_one_not_due():
    assert coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.herpes_zoster, "not_due")]) == []


def test_unlisted_pair_general_rule():
    # dT + flu is not named by a source: the general rule for non-live vaccines (D01 p.43).
    notes = coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.dtp, "booster_due")])
    assert [(n.outcome, n.reason.template) for n in notes] == [("same_visit_ok", "coadmin_general_non_live")]
    assert {(c.doc_id, c.page) for c in notes[0].citations} == {("D01", 43)}


def test_vaccine_outside_the_general_rule_is_unknown(monkeypatch):
    # A vaccine not listed as non-live (e.g. a live vaccine added later): 'unknown', never a yes.
    rules = coadmin.coadmin_rules()
    general = {**rules["general"], "non_live": [v for v in rules["general"]["non_live"] if v != "dtp"]}
    monkeypatch.setattr(coadmin, "coadmin_rules", lambda: {**rules, "general": general})
    notes = coadministration([answer(Vaccine.influenza, "due"), answer(Vaccine.dtp, "booster_due")])
    assert [(n.outcome, n.reason.template, n.citations) for n in notes] == [("unknown", "coadmin_unknown", [])]
