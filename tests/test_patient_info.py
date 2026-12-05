"""Patient information (engine/rules/_patient_info.yaml): benefit and side effects per
vaccine, each a template in all four languages with verbatim sources (quotes are checked
by tests/test_quotes.py). Runs without the data pack except the API test."""
import json
import re
from pathlib import Path

import pytest
import yaml

from contracts.models import Vaccine
from engine.patient_info import patient_info, patient_info_rules

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "web" / "src" / "i18n"
BRANDS = re.compile(r"[®™]|\b(shingrix|zostavax|abrysvo|arexvy|mresvia|comirnaty|spikevax|nuvaxovid|"
                    r"prevenar|vaxneuvance|capvaxive|pneumovax|encepur|fsme-immun|boostrix|revaxis|"
                    r"td-pur|menveo|menquadfi|bexsero|efluelda|fluad)\b", re.I)


def _templates() -> set[str]:
    rules = patient_info_rules()
    found = {rules["general"]["template"], *(e["template"] for e in rules["cost"].values())}
    for sections in rules["vaccines"].values():
        found |= {e["template"] for e in sections.values()}
    return found | {"pt_ask_pharmacist", "pt_section_benefit", "pt_section_side_effects",
                    "pt_section_cost", "pt_info_link", "pt_info_title",
                    "pt_cost_covered", "pt_cost_not_covered", "pt_cost_medical_order",
                    "pt_cost_from_age_covered", "pt_cost_from_age_not_covered",
                    "pt_status_due_from_age", "pt_status_due_from_date", "pt_status_not_recommended"}


def test_every_patient_info_template_exists_in_all_four_languages():
    for lang in ("de", "fr", "en", "it"):
        texts = json.loads((I18N / f"{lang}.json").read_text())
        missing = sorted(t for t in _templates() if not texts.get(t))
        assert not missing, f"{lang}.json is missing {missing}"
        branded = sorted(t for t in _templates() if BRANDS.search(texts[t]))
        assert not branded, f"{lang}.json patient info names a product: {branded}"


def test_templates_are_patient_texts_and_citations_resolve():
    rules = patient_info_rules()
    for v, sections in rules["vaccines"].items():
        Vaccine(v)  # a real vaccine id
        assert set(sections) <= {"benefit", "side_effects"}
        for s, e in sections.items():
            assert e["template"] == f"pt_{v}_{s}" and e["id"] == f"pt.{v}.{s}"
            assert e["citations"] and all(c in rules["citations"] for c in e["citations"])
    assert rules["general"]["template"] == "pt_general_safety"
    for e in rules["cost"].values():
        assert e["citations"] and all(rules["citations"][c]["doc_id"] == "D02" for c in e["citations"])


def test_all_eight_vaccines_have_both_sections_today():
    for v in Vaccine:
        assert [p.section for p in patient_info(v)] == ["benefit", "side_effects", "general_safety",
                                                         "cost_rule", "cost_franchise"], v


def test_a_vaccine_without_a_side_effect_source_has_no_side_effect_section():
    """No source → nothing: no own section and no general safety sentence in its place."""
    rules = yaml.safe_load((ROOT / "engine" / "rules" / "_patient_info.yaml").read_text())
    del rules["vaccines"]["tbe"]["side_effects"]
    info = patient_info(Vaccine.tbe, rules)
    assert [p.section for p in info] == ["benefit", "cost_rule", "cost_franchise"]
    del rules["vaccines"]["rsv"]
    assert [p.section for p in patient_info(Vaccine.rsv, rules)] == ["cost_rule", "cost_franchise"]
    assert "general_safety" in [p.section for p in patient_info(Vaccine.influenza, rules)]


def test_patient_info_never_depends_on_the_patient():
    from api.service import evaluate
    from conftest import GENERATED
    if not (GENERATED / "cantons.json").exists():
        pytest.skip("data pack not built")
    from contracts.models import EvaluateRequest
    base = {"profile": {"canton": "ZH"}, "vaccines": ["herpes_zoster", "rsv"]}
    a = evaluate(EvaluateRequest(**base, facts={"age": 55}))
    b = evaluate(EvaluateRequest(**base, facts={"age": 80, "immunodeficiency": "yes"}))
    assert [x.patient_info for x in a.answers] == [x.patient_info for x in b.answers]
    hz = a.answers[0].patient_info
    assert hz[1].citations[0].doc_id == "P06" and hz[1].citations[0].title  # enriched from sources.json
    assert hz[1].citations[0].version and hz[1].citations[0].url.startswith("https://www.bag.admin.ch/")
