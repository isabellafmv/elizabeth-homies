"""Counter assistant: search, routing, /assistant endpoints, update check.
Needs data/generated/sources.json (skipped otherwise)."""
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import app
from assistant.route import TOPICS, route
from assistant.search import search
from sources.store import public_doc_ids
from assistant.update_check import compare
from contracts.models import Citation, Vaccine
from sources.store import docs, quote_found

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "web" / "src" / "i18n"
ROCHAT = {
    "age": 67, "has_record": "yes",
    "history": [{"vaccine": "herpes_zoster", "product": "Shingrix", "date": "2026-10-15", "dose_no": 1,
                 "raw_text": "Shingrix (1re dose) 15.10.2026"},
                {"vaccine": "dtp", "product": "Td-pur", "date": "2004-09-07", "raw_text": "Td-pur Lot: 4402312C"}],
}


# --- search -------------------------------------------------------------------

@pytest.mark.parametrize("q", ["Why is RSV not covered?", "zona à partir de 65 ans", "Schwangere Impfung Apotheke",
                               "Tetanus Auffrischimpfung Erwachsene", "pharmacist vaccination 16 years OKP"])
def test_search_passages_are_verbatim_and_public(q):
    hits = search(q, 5)
    assert hits
    for h in hits:
        assert h.doc_id in public_doc_ids()  # never the booklets or the GSK table (T01)
        assert quote_found(Citation(doc_id=h.doc_id, page=h.page, quote=h.quote)), (q, h)


def test_search_finds_the_right_page():
    top = search("Herpes Zoster 65 Jahre 2 Dosen", 3)
    assert any(h.doc_id == "D01" and h.page == 15 for h in top)
    first = search("Schwangere ärztlich angeordnet", 1)[0]
    assert (first.doc_id, first.page) == ("D03", 4)


# --- routing --------------------------------------------------------------------

@pytest.mark.parametrize("q,topic", [
    ("Kann sie heute Grippe und Gürtelrose zusammen bekommen?", "coadministration"),
    ("When is dose 2 of shingles?", "schedule"),
    ("Quand est la prochaine dose de rappel tétanos ?", "schedule"),
    ("Darf ich hier gegen Pneumokokken impfen?", "permission"),
    ("Puis-je vacciner contre le zona ici ?", "permission"),
    ("Posso vaccinare contro l'influenza?", "permission"),
    ("Is she due for a tetanus booster?", "due"),
    ("Is the flu shot covered for her?", "coverage"),
])
def test_rule_questions_go_to_the_rules(q, topic):
    r = route(q)
    assert (r.route, r.topic) == ("rules", topic)


@pytest.mark.parametrize("q", ["Why is RSV not covered?", "Pourquoi le vaccin RSV n'est-il pas remboursé ?",
                               "What are the side effects of the RSV vaccine?", "Wie lange schützt die FSME-Impfung?"])
def test_knowledge_questions_go_to_the_documents(q):
    assert route(q).route == "model"


def test_vaccines_detected():
    assert route("Grippe und Gürtelrose zusammen?").vaccines == [Vaccine.influenza, Vaccine.herpes_zoster]


# --- endpoints ---------------------------------------------------------------------

def test_rule_question_answered_by_the_rules_documents_only_on_click():
    q = {"question": "Darf ich Herrn Rochat hier gegen Zona impfen?", "canton": "NE", "facts": ROCHAT}
    r = client.post("/api/assistant/prepare", json=q).json()
    assert r["route"] == "rules" and r["topic"] == "permission"
    assert r["message"]["template"] == "assistant_rules_answer"
    # The verdict is the engine's, the same as the result card.
    card = client.post("/api/evaluate", json={"profile": {"canton": "NE"}, "facts": ROCHAT,
                                              "vaccines": ["herpes_zoster"]}).json()["answers"][0]
    (a,) = r["answers"]
    assert {k: a[k] for k in ("status", "coverage", "canton", "may_vaccinate_here")} == \
        {k: card[k] for k in ("status", "coverage", "canton", "may_vaccinate_here")}
    # Optional background from the documents: scrubbed preview, sent only on click.
    assert "Rochat" not in r["outgoing_text"] and r["token"]


def test_rule_question_without_canton_points_to_the_card():
    r = client.post("/api/assistant/prepare", json={"question": "Darf ich gegen Zona impfen?"}).json()
    assert r["route"] == "rules" and r["answers"] == []
    assert r["message"]["template"] == "assistant_rules_permission"


def test_prepare_scrubs_and_sends_no_context():
    r = client.post("/api/assistant/prepare", json={
        "question": "Herr Rochat, geb. 02.08.1959, Td-pur Lot 4402312C: warum ist RSV nicht gedeckt?",
        "canton": "NE", "facts": ROCHAT,
        "known": {"names": ["Pierre-Alain Rochat"], "dates": ["1959-08-02"]},
    }).json()
    out = r["outgoing_text"]
    assert r["route"] == "model" and r["token"]
    for secret in ("Rochat", "1959", "4402312C", "2026-10-15", "15.10.2026", "Shingrix", "67"):
        assert secret not in out, out
    # The preview is exactly what leaves: the scrubbed question line, no coarse context.
    assert out.startswith("Question: ") and "\n" not in out
    assert "Context" not in out and "65–69" not in out and "NE" not in out
    assert {x["kind"] for x in r["redactions"]} >= {"NAME", "DATE", "LOT"}
    for x in r["redactions"]:
        assert out[x["start"]:x["end"]].startswith("[")


def test_ask_answers_with_verbatim_passages():
    prep = client.post("/api/assistant/prepare", json={"question": "Warum wird die RSV-Impfung nicht vergütet?"}).json()
    r = client.post("/api/assistant/ask", json={"outgoing_text": prep["outgoing_text"], "token": prep["token"]})
    body = r.json()
    assert r.status_code == 200 and body["answer"]["template"] == "assistant_answer_passages"
    assert body["model"] == "none" and body["summary"] is None
    assert body["citations"] and all(quote_found(Citation(**c)) for c in body["citations"])
    assert r.headers["cache-control"] == "no-store"


def test_ask_refuses_text_not_from_prepare():
    prep = client.post("/api/assistant/prepare", json={"question": "Warum ist RSV nicht gedeckt?"}).json()
    tampered = prep["outgoing_text"] + " Name: Pierre-Alain Rochat"
    r = client.post("/api/assistant/ask", json={"outgoing_text": tampered, "token": prep["token"]})
    assert r.status_code == 400


def test_ask_says_i_dont_know_without_a_passage():
    prep = client.post("/api/assistant/prepare", json={"question": "xyzzy quux blorf"}).json()
    body = client.post("/api/assistant/ask", json={"outgoing_text": prep["outgoing_text"], "token": prep["token"]}).json()
    assert body["answer"]["template"] == "assistant_no_passage" and body["citations"] == []


def test_search_endpoint():
    r = client.post("/api/assistant/search", json={"query": "Herpes Zoster 65 Jahre"}).json()
    assert r["passages"] and r["passages"][0]["version"]


# --- update check ---------------------------------------------------------------------

def test_unchanged_documents_flag_nothing():
    assert compare(docs(), docs()) == []


def test_changed_page_flags_the_rules_that_cite_it():
    new = {"D03": copy.deepcopy(docs()["D03"])}
    p4 = next(p for p in new["D03"]["pages"] if p["page"] == 4)
    p4["text"] = p4["text"].replace("ärztlich angeordnet", "in der Apotheke verabreicht")
    found = {(f.change, tuple(f.passage.rule_ids)) for f in compare(docs(), new)}
    assert ("quote_missing", ("stop.pregnancy", "stop.pregnancy_stated")) in found


def test_moved_quote_is_reported_with_its_new_page():
    new = {"D03": copy.deepcopy(docs()["D03"])}
    pages = {p["page"]: p for p in new["D03"]["pages"]}
    pages[4]["text"], pages[5]["text"] = pages[5]["text"], pages[4]["text"]
    moved = [f for f in compare(docs(), new) if f.change == "quote_moved"]
    assert moved and moved[0].new_pages == [5]


# --- text ---------------------------------------------------------------------------------

def test_assistant_templates_in_every_language():
    ids = {f"assistant_rules_{t}" for t, _ in TOPICS} | {
        "assistant_preview_ready", "assistant_answer_passages", "assistant_no_passage", "assistant_layer_unavailable",
        "assistant_layer_1", "assistant_layer_2", "assistant_layer_3", "assistant_layer_status_applied",
        "assistant_layer_status_off", "assistant_layer_status_unavailable"}
    for lang in ("de", "fr", "en", "it"):
        keys = set(json.loads((I18N / f"{lang}.json").read_text()))
        assert not ids - keys, f"{lang}.json is missing {sorted(ids - keys)}"


# --- chat: follow-up questions ---------------------------------------------------------

@pytest.mark.parametrize("previous, question, route_, topic, vaccines", [
    (["Darf ich ihr die Grippeimpfung geben?"], "und Covid?", "rules", "permission", ["covid19"]),
    (["Kann ich Grippe mit Covid impfen?"], "und RSV?", "rules", "coadministration", ["influenza", "covid19", "rsv"]),
    (["Ab welchem Alter wird die Herpes-Zoster-Impfung empfohlen?"], "Und wie viele Dosen?", "model", None, ["herpes_zoster"]),
    (["Darf ich ihr die Grippeimpfung geben?"], "Warum wird RSV nicht vergütet?", "model", None, ["rsv"]),
    ([], "und Covid?", "model", None, ["covid19"]),
])
def test_follow_up_questions_use_the_chat(previous, question, route_, topic, vaccines):
    from assistant.route import route_in_chat
    r = route_in_chat(question, previous)
    assert (r.route, r.topic, [v.value for v in r.vaccines]) == (route_, topic, vaccines)


def test_follow_up_answered_by_the_rules_for_its_vaccine():
    r = client.post("/api/assistant/prepare", json={
        "question": "und Covid?", "previous": ["Darf ich Herrn Rochat gegen Grippe impfen?"],
        "canton": "NE", "facts": ROCHAT}).json()
    assert r["route"] == "rules" and [a["vaccine"] for a in r["answers"]] == ["covid19"]


def test_earlier_questions_are_scrubbed_and_sent_as_context_only():
    r = client.post("/api/assistant/prepare", json={
        "question": "Und wie viele Dosen?",
        "previous": ["Herr Rochat, geb. 02.08.1959: ab welchem Alter Herpes Zoster?"],
        "canton": "NE", "facts": ROCHAT,
        "known": {"names": ["Pierre-Alain Rochat"], "dates": ["1959-08-02"]}}).json()
    out = r["outgoing_text"]
    assert out.startswith("Question: Und wie viele Dosen?\nEarlier question: ") and r["token"]
    for secret in ("Rochat", "1959", "02.08"):
        assert secret not in out
    for red in r["redactions"]:  # positions point into the full outgoing text
        assert out[red["start"]] == "[" and out[red["end"] - 1] == "]"


# --- "Welche Impfungen braucht ...?": the overview over all eight, from the rules ---------

OVERVIEW_65 = "Was muss eine 65 jährige Frau für Impfungen haben?"


def test_overview_for_an_age_lists_all_eight_from_the_rules_and_sends_nothing():
    r = client.post("/api/assistant/prepare", json={"question": OVERVIEW_65, "canton": "VD"}).json()
    assert (r["route"], r["topic"]) == ("rules", "overview")
    assert r["message"] == {"template": "assistant_overview_example", "params": {"age": 65}}
    assert not r["token"] and not r["outgoing_text"]  # no model, nothing leaves
    assert r["example_facts"]["age"] == 65 and r["example_facts"]["sex"] == "f"
    status = {a["vaccine"]: a["status"] for a in r["answers"]}
    assert set(status) == {v.value for v in Vaccine}
    # BAG plan for 65-year-olds: flu, Covid, shingles, pneumococcal (D01), each with its source.
    for v in ("influenza", "covid19", "herpes_zoster", "pneumococcal"):
        assert status[v] == "due"
    assert all(a["citations"] for a in r["answers"] if a["status"] == "due")
    # The same as the engine for that age: the cards are the rules' answers, not new ones.
    card = client.post("/api/evaluate", json={"profile": {"canton": "VD"}, "facts": r["example_facts"]}).json()
    assert status == {a["vaccine"]: a["status"] for a in card["answers"]}


def test_overview_without_age_or_patient_asks_for_the_age_then_answers_the_follow_up():
    q = "Welche Impfungen sind alle notwendig generell?"
    r = client.post("/api/assistant/prepare", json={"question": q, "canton": "VD"}).json()
    assert (r["route"], r["topic"], r["answers"]) == ("rules", "overview", [])
    assert r["message"]["template"] == "assistant_overview_need_age" and not r["token"]
    r = client.post("/api/assistant/prepare", json={"question": "65", "previous": [q], "canton": "VD"}).json()
    assert r["topic"] == "overview" and r["example_facts"]["age"] == 65 and len(r["answers"]) == 8


def test_overview_without_age_is_for_the_session_patient():
    r = client.post("/api/assistant/prepare", json={
        "question": "Welche Impfungen braucht er?", "canton": "NE", "facts": ROCHAT}).json()
    assert r["topic"] == "overview" and r["example_facts"] is None and len(r["answers"]) == 8
    assert r["message"]["template"] == "assistant_rules_answer"


def test_overview_follow_ups_keep_the_age():
    first = [OVERVIEW_65]
    r = client.post("/api/assistant/prepare", json={"question": "und Covid?", "previous": first, "canton": "VD"}).json()
    assert [a["vaccine"] for a in r["answers"]] == ["covid19"] and r["example_facts"]["age"] == 65
    r = client.post("/api/assistant/prepare", json={
        "question": "und für einen 30-jährigen Mann?", "previous": first, "canton": "VD"}).json()
    assert r["example_facts"]["age"] == 30 and r["example_facts"]["sex"] == "m"
    assert {a["vaccine"]: a["status"] for a in r["answers"]}["herpes_zoster"] == "not_due"


@pytest.mark.parametrize("q, age", [
    ("Was muss eine 65 jährige Frau für Impfungen haben?", 65),
    ("Welche Impfungen braucht man ab 65?", 65),
    ("Which vaccines does a 65-year-old woman need?", 65),
    ("Quels vaccins faut-il pour une femme de 70 ans ?", 70),
    ("Quali vaccini servono a una donna di 75 anni?", 75),
    ("Welche Impfungen sind empfohlen?", None),
])
def test_overview_questions_and_their_age(q, age):
    from assistant.route import age_in
    assert (route(q).route, route(q).topic, age_in(q)) == ("rules", "overview", age)


@pytest.mark.parametrize("q", [
    "Welche Impfungen braucht man vor einer Reise nach Thailand?",  # travel: not the eight cards
    "Welche Impfungen werden in der Schwangerschaft empfohlen?",    # pregnancy: a session fact
    "Welche Pneumokokken-Impfung wird ab 65 empfohlen?",            # one vaccine named
    "Wie wirken Impfungen?",
])
def test_not_an_overview(q):
    assert route(q).topic != "overview"


@pytest.mark.parametrize("q", [
    "Welche Impfungen sind bei fehlender oder eingeschränkter Milzfunktion empfohlen?",
    "Welche Impfungen sollten vor Beginn einer immunsuppressiven Therapie geprüft werden?",
    "Eine Person beginnt eine Tätigkeit im Gesundheitswesen. Welchen Impfschutz sollte sie nachweisen?",
    "Welche Impfungen sollten enge Kontaktpersonen eines Neugeborenen prüfen?",
    "Welche unerwünschten Impferscheinungen muss ich an Swissmedic melden?",
    "Welche Impfempfehlungen haben sich gegenüber der vorherigen Ausgabe geändert?",
])
def test_conditions_jobs_and_reporting_go_to_the_documents_not_the_overview(q):
    # These had been asked "Für welches Alter?": the documents (or Impfplan Tabelle 5 for a
    # condition) answer them, the eight cards for an age don't.
    assert route(q).topic != "overview"


def test_overview_keeps_a_plain_chronic_illness():
    # "mit Diabetes": the eight cards for 65, which say what depends on a chronic illness.
    q = "Eine 65-jährige Person mit Diabetes kommt zur Impfberatung. Welche Impfungen sollte ich prüfen?"
    assert route(q).topic == "overview"


def test_rule_question_without_a_vaccine_asks_which_one():
    r = client.post("/api/assistant/prepare", json={
        "question": "Darf ich diese Impfung in meinem Kanton ohne Verschreibung durchführen?", "canton": "VD"}).json()
    assert r["route"] == "rules" and r["message"]["template"] == "assistant_rules_which_vaccine"
    r = client.post("/api/assistant/prepare", json={
        "question": "Grippe", "previous": ["Darf ich diese Impfung in meinem Kanton ohne Verschreibung durchführen?"],
        "canton": "VD"}).json()
    assert [a["vaccine"] for a in r["answers"]] == ["influenza"]


def test_switching_manufacturer_is_a_knowledge_question():
    assert route("Darf ich innerhalb dieser Impfserie den Hersteller wechseln?").route == "model"


# --- Impfplan Tabelle 5: "Welche Impfungen bei …?" from the table, never a model --------

def _rows(q):
    r = client.post("/api/assistant/prepare", json={"question": q, "canton": "VD"}).json()
    return r, {x["id"]: x["vaccines"] for x in r["risk_rows"]}


@pytest.mark.parametrize("q, expected", [
    # Read from the PDF pages 33-34 (D01); these are the rows the counter questions failed on.
    ("Welche Impfungen sollte ich bei einer Person mit chronischer Lebererkrankung prüfen?",
     {"chronic_liver": ["influenza", "hepatitis_a", "hepatitis_b"],
      "cirrhosis": ["influenza", "covid19", "pneumococcal", "hepatitis_a", "hepatitis_b"]}),
    ("Welche Impfungen sind bei fehlender oder eingeschränkter Milzfunktion empfohlen?",
     {"asplenia": ["influenza", "pneumococcal", "meningococcal"]}),
    ("Welche Impfempfehlungen gelten für eine Person mit chronischer Niereninsuffizienz?",
     {"renal_insufficiency": ["influenza", "covid19", "pneumococcal", "herpes_zoster"]}),
    ("Welche Impfungen bei Leberzirrhose?",
     {"cirrhosis": ["influenza", "covid19", "pneumococcal", "hepatitis_a", "hepatitis_b"]}),
    ("Quels vaccins pour un patient avec une BPCO ?",
     {"copd": ["influenza", "covid19", "pneumococcal", "herpes_zoster"]}),
])
def test_condition_questions_are_answered_from_table_5(q, expected):
    r, rows = _rows(q)
    assert (r["route"], r["topic"]) == ("rules", "risk_table") and not r["token"]  # nothing is sent
    assert rows == expected
    assert r["message"]["template"] == "assistant_risk_table"
    # Every row shows its condition verbatim with page, and the table's remarks come along.
    assert all(x["citation"]["doc_id"] == "D01" and x["citation"]["page"] in (33, 34) for x in r["risk_rows"])
    assert {c["page"] for c in r["risk_sources"]} == {33}


def test_table_5_marks_the_stage_and_the_footnote():
    _, _ = _rows("Welche Impfungen bei COPD?")
    r, _ = _rows("Welche Impfungen bei COPD?")
    assert r["risk_rows"][0]["stage"] == ["covid19", "pneumococcal", "herpes_zoster"]
    r, rows = _rows("Welche Impfungen nach einer Lebertransplantation?")
    assert list(rows) == ["sot_recipient"]
    assert r["risk_rows"][0]["footnote"]["quote"] == "1) 12 Monate nach Lebertransplantation"


def test_table_5_rows_are_consistent():
    from assistant import risk_table
    rows = risk_table.rows()
    assert len(rows) == 30 and len({r.id for r in rows}) == 30
    for r in rows:
        assert r.vaccines and set(r.stage) <= set(r.vaccines)
        assert not {"rsv", "pertussis"} & set(r.vaccines)  # empty columns in part a (PDF p.33-34)


@pytest.mark.parametrize("q", [
    "Welche Vorgaben gelten für Lebendimpfstoffe bei immunsupprimierten Personen?",  # a product rule
    "Ein Patient nimmt Immunsuppressiva. Welche Angaben zur Therapie brauche ich für die Impfberatung?",
    "Welche Pneumokokken-Impfung wird bei Asplenie empfohlen?",  # one vaccine named: the documents
    "Welche Impfungen sind während einer Schwangerschaft empfohlen?",  # part b: documents, with timing
])
def test_not_a_table_5_question(q):
    assert route(q).topic != "risk_table"


def test_age_and_condition_get_the_cards_and_the_row():
    r = client.post("/api/assistant/prepare", json={
        "question": "Eine 65-jährige Person mit Diabetes kommt zur Impfberatung. Welche Impfungen sollte ich prüfen?",
        "canton": "VD"}).json()
    assert r["topic"] == "overview" and len(r["answers"]) == 8
    assert [x["id"] for x in r["risk_rows"]] == ["diabetes"]


def test_table_5_follow_up_and_unknown_condition():
    first = "Welche Impfungen bei chronischer Lebererkrankung?"
    r = client.post("/api/assistant/prepare", json={"question": "und bei Asplenie?", "previous": [first],
                                                    "canton": "VD"}).json()
    assert r["topic"] == "risk_table" and [x["id"] for x in r["risk_rows"]] == ["asplenia"]
    r = client.post("/api/assistant/prepare", json={"question": "und sonst?", "previous": [first],
                                                    "canton": "VD"}).json()
    assert r["message"]["template"] == "assistant_risk_table_which_condition" and r["risk_rows"] == []
