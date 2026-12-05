"""WP2 canton layer: every citation is verbatim, every flag lands where the
data says it should. Needs data/generated/cantons.json (skipped otherwise)."""
import pytest

from cantons.lookup import assess, flags, table
from contracts.models import PatientFacts, Vaccine
from engine.config import GENERATED
from sources.store import quote_found

CANTONS = sorted(table()["cantons"]) if (GENERATED / "cantons.json").exists() else []
HEALTHY_40 = PatientFacts(age=40, has_record="yes", pregnant="no", immunodeficiency="no")


def test_table_complete():
    assert len(CANTONS) == 26
    assert len(table()["rules"]) == 26 * len(Vaccine)


@pytest.mark.parametrize("canton", CANTONS)
def test_every_citation_is_verbatim(canton):
    for v in Vaccine:
        cv = assess(canton, v, HEALTHY_40)
        for c in [cv.result.citation, *cv.citations]:
            if c.doc_id != "T01" and not (GENERATED / "sources.json").exists():
                continue
            assert quote_found(c), f"{canton}|{v.value}: {c.doc_id} quote not found: {c.quote!r}"


@pytest.mark.parametrize("canton,flag", sorted(flags()["canton_flags"].items()) if CANTONS else [])
def test_canton_flag_quote_is_in_its_cell(canton, flag):
    assert flag["quote"] in table()["cantons"][canton][flag["field"]]


@pytest.mark.parametrize("canton", ["GL", "AI", "JU", "GE", "NE"])
def test_weak_evidence_cantons_are_low_confidence(canton):
    for v in Vaccine:
        assert assess(canton, v, HEALTHY_40).result.low_confidence, f"{canton}|{v.value}"


def test_well_sourced_canton_is_not_low_confidence():
    assert not any(assess("ZH", v, HEALTHY_40).result.low_confidence for v in Vaccine)


def test_conflicts_are_exactly_the_known_ones():
    found = {
        (c, v.value)
        for c in CANTONS for v in Vaccine
        if "canton.conflict.cantonal_prevails" in assess(c, v, HEALTHY_40).rule_ids
    }
    assert found == {("NE", "pneumococcal"), ("NE", "meningococcal"), ("NE", "herpes_zoster")}


def test_conflict_cites_both_sources():
    cv = assess("NE", Vaccine.pneumococcal, HEALTHY_40)
    assert cv.result.permission == "not_in_list"
    assert cv.result.citation.doc_id == "T01"
    assert any(c.doc_id == "D04" for c in cv.citations)


def test_unknown_canton_is_uncertain_never_allowed():
    cv = assess("XX", Vaccine.influenza, HEALTHY_40)
    assert cv.result.permission == "uncertain"
    assert cv.result.low_confidence


def test_unknown_age_is_asked_where_a_minimum_age_applies():
    cv = assess("ZH", Vaccine.influenza, PatientFacts(has_record="yes"))
    assert "age" in cv.missing_facts
