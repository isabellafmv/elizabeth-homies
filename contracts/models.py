"""Shared data contracts. Every work package codes against these shapes.

Change them only together (they are the interface between WP1-WP4). The web app
gets TypeScript types generated from the API's OpenAPI schema, so a change here
reaches the frontend with `npm run gen:types`.
"""
from __future__ import annotations

import datetime as dt
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

YesNoUnknown = Literal["yes", "no", "unknown"]

# The eight case vaccines. Names match the cantonal table's 'Vaccine' column
# via VACCINE_TABLE_NAMES, so engine and canton layer use one list.
class Vaccine(str, Enum):
    influenza = "influenza"
    covid19 = "covid19"
    tbe = "tbe"
    herpes_zoster = "herpes_zoster"
    dtp = "dtp"
    pneumococcal = "pneumococcal"
    meningococcal = "meningococcal"
    rsv = "rsv"


VACCINE_TABLE_NAMES = {
    Vaccine.influenza: "Influenza",
    Vaccine.covid19: "COVID-19",
    Vaccine.tbe: "TBE (FSME)",
    Vaccine.herpes_zoster: "Herpes zoster (shingles)",
    Vaccine.dtp: "Diphtheria-tetanus-pertussis booster (± polio)",
    Vaccine.pneumococcal: "Pneumococcal",
    Vaccine.meningococcal: "Meningococcal",
    Vaccine.rsv: "RSV",
}


class PharmacyProfile(BaseModel):
    """Set once per branch. The canton is where the PHARMACY is, not the patient."""
    canton: str = Field(pattern=r"^[A-Z]{2}$")
    branch_name: str = ""
    language: Literal["de", "fr", "it", "en"] = "de"


class HistoryEntry(BaseModel):
    vaccine: Vaccine | None = None  # None = could not be identified -> 'info_missing'
    product: str | None = None      # as read; shown as evidence, never recommended
    date: dt.date | None = None        # None = unreadable
    dose_no: int | None = None
    origin: Literal["booklet", "stated"] = "booklet"
    confidence: float = Field(default=1.0, ge=0, le=1)
    confirmed: bool = False          # pharmacist confirmed a low-confidence read
    raw_text: str | None = None      # what the reader saw, for the confirm screen
    # Vaccine type as read, where a rule needs it (e.g. "dT", "dTpa", "PCV13", "PCV20",
    # "PPV23"). None = not read: a rule that needs the type asks instead of guessing.
    vaccine_code: str | None = None
    # Reader warnings, e.g. "wrong_page" (entry sits on another vaccine's page).
    # A flagged entry counts only once the pharmacist confirmed it.
    flags: list[str] = []
    # Where the reader found the row, so the pharmacist can check it against the physical
    # booklet (the "as in the booklet" view). Photo = upload order, 0-based; page = 2*photo+1
    # (left) or +2 (right); row = 1-based from the top; section = the printed page heading.
    # None = not known (typed in, mock reader). Display only: no rule reads them.
    photo: int | None = Field(default=None, ge=0)
    page: int | None = Field(default=None, ge=1)
    row: int | None = Field(default=None, ge=1)
    section: Literal["dtp_polio", "mmr", "tbe", "influenza", "other"] | None = None


class BookletPerson(BaseModel):
    """The booklet's personal-data page, minimised to what the rules need.
    Never name, address, allergies or canton (the pharmacy's canton counts)."""
    birth_date: dt.date | None = None   # None = not found, or not read to the day
    sex: Literal["f", "m"] | None = None
    confidence: float = Field(default=0.0, ge=0, le=1)  # lowest of birth date and sex
    raw_text: str | None = None         # birth date as written
    # "needs_review" = the reader doubts a field. Like a booklet entry, the person
    # pre-fills the form only without flags and with confidence >= MIN_READ_CONFIDENCE.
    flags: list[str] = []


class BookletRead(BaseModel):
    """POST /read-booklet: the personal data (if found) plus one entry per vaccination row."""
    person: BookletPerson | None = None
    entries: list[HistoryEntry] = []


class PatientFacts(BaseModel):
    """Everything the rules may use. Nothing here is persisted."""
    age: int | None = Field(default=None, ge=0, le=130)   # manual entry; birth_date wins when given
    birth_date: dt.date | None = None                       # age = full years on `today` (engine/facts.py)
    sex: Literal["f", "m", "unknown"] = "unknown"           # only gates the pregnancy question
    has_record: YesNoUnknown = "unknown"          # booklet or other documentation present
    pregnant: YesNoUnknown = "unknown"
    immunodeficiency: YesNoUnknown = "unknown"    # incl. immunosuppressive therapy
    chronic_illness: YesNoUnknown = "unknown"
    acute_illness_today: YesNoUnknown = "unknown"
    previous_severe_reaction: YesNoUnknown = "unknown"
    recent_injury: YesNoUnknown = "unknown"
    # Asked only when a rule needs it (see engine/README.md):
    wound_clean_superficial: YesNoUnknown = "unknown"  # dT after injury: clean, superficial wound
    tbe_exposure: YesNoUnknown = "unknown"         # lives in / visits a TBE risk area (CH except TI)
    pcv_risk_condition: YesNoUnknown = "unknown"   # pneumococcal risk list (D01 p.26-27, D02 p.11)
    men_risk_condition: YesNoUnknown = "unknown"   # meningococcal risk list (D01 p.25, D02 p.12)
    rsv_high_risk: YesNoUnknown = "unknown"        # 65-74, D05 Tabelle 3 right column
    rsv_very_high_risk: YesNoUnknown = "unknown"   # 18-64, D05 Tabelle 3 left column
    history: list[HistoryEntry] = []


class Citation(BaseModel):
    doc_id: str            # D01..D05 or T01 (cantonal table), see 04_Sources_metadata
    page: int | None = None
    quote: str             # verbatim passage; tests check it exists on that page
    version: str | None = None
    url: str | None = None
    title: str | None = None


class Text(BaseModel):
    """Never free text: a template id plus parameters, rendered per language in web/i18n."""
    template: str
    params: dict[str, str | int | float | None] = {}


Status = Literal["due", "not_due", "booster_due", "catch_up", "info_missing", "doctor_needed"]
Coverage = Literal["covered", "not_covered", "medical_order", "unknown"]
CantonPermission = Literal["allowed", "not_in_list", "follow_up_only", "below_min_age", "uncertain"]


class CantonResult(BaseModel):
    permission: CantonPermission
    canton: str
    low_confidence: bool = False
    conflict_note: str | None = None
    citation: Citation


class PatientInfo(BaseModel):
    """One plain-language section for the patient (sheet and 'Why?' view): what the vaccine
    protects against, what to expect after it, the general safety sentence, or a general OKP
    passage (cost_rule, cost_franchise) shown next to the patient's own coverage. Fixed text
    (a template id, engine/rules/_patient_info.yaml), never generated; it decides nothing.
    A section without an official source is not sent at all."""
    section: Literal["benefit", "side_effects", "general_safety", "cost_rule", "cost_franchise"]
    text: Text
    citations: list[Citation] = []


class CoverageNote(BaseModel):
    """Why the answer has its OKP coverage: one template sentence plus the passages it
    rests on (engine/rules/_coverage.yaml). Never a percentage or amount the sources don't state."""
    reason: Text
    citations: list[Citation] = []


class VaccineAnswer(BaseModel):
    vaccine: Vaccine
    status: Status
    next_date: dt.date | None = None
    coverage: Coverage = "unknown"
    coverage_note: CoverageNote | None = None  # the coverage, explained (always set by the engine)
    canton: CantonResult | None = None
    may_vaccinate_here: bool = False   # final verdict for the result card
    reasons: list[Text] = []
    calculation: list[Text] = []       # 'Show calculation' steps
    citations: list[Citation] = []
    missing_facts: list[str] = []      # facts still needed -> the questions to ask
    rule_ids: list[str] = []           # which rules fired (audit, no patient data)
    patient_info: list[PatientInfo] = []  # patient sheet: benefit, side effects (same for every patient)


class EvaluateRequest(BaseModel):
    profile: PharmacyProfile
    facts: PatientFacts
    vaccines: list[Vaccine] | None = None   # None = all eight
    today: dt.date | None = None               # defaults to config TODAY (05.12.2026 for the hack)


class CoadminNote(BaseModel):
    """May two vaccines that are due now be given at the same visit? Only pairs a
    source names are reported; an unlisted pair means 'check the product information'."""
    vaccines: list[Vaccine]
    outcome: Literal["same_visit_ok", "interval_needed", "unknown"]
    reason: Text
    citations: list[Citation] = []


PlanKind = Literal["next_dose", "booster", "seasonal", "age_milestone"]
# now = medically due today (or overdue); date = from that day on; from_date = from that day
# on (e.g. a birthday); season = the window the source gives (window_end if it names one);
# from_age = only the age is known (no birth date): `when` is None, the age is in reason.params.
WhenPrecision = Literal["now", "date", "from_date", "season", "from_age"]


class PlanItem(BaseModel):
    """One future (or overdue) vaccination for the patient's take-home timeline
    (engine/plan.py). Dates come only from the rules; nothing is guessed."""
    vaccine: Vaccine
    kind: PlanKind
    when: dt.date | None = None
    when_precision: WhenPrecision
    window_end: dt.date | None = None   # season only: last day of the source's window
    reason: Text                        # pt_plan_<kind> (or pt_plan_now / pt_plan_postponed)
    note: Text | None = None            # e.g. the RSV timing window
    citations: list[Citation] = []


class EvaluateResponse(BaseModel):
    answers: list[VaccineAnswer]
    next_questions: list[str]               # fact names, most decisive first
    rules_version: str
    # Which data answered (VERSION.json of data/generated: date + content hash). Audit
    # only, next to rules_version; never patient data.
    data_version: str
    coadministration: list[CoadminNote] = []  # for vaccines due now
    plan: list[PlanItem] = []  # the patient's next vaccinations, sorted by date (engine/plan.py)
