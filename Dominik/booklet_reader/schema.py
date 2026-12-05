"""Output format of the booklet reader: one Booklet = patient data + one Entry per vaccination row.

The vision model fills the *_raw fields. Everything derived (ISO dates, age, canton,
vaccine_code) is computed in code, never by the model, so it can be checked.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, computed_field

# Case rule: use 5 December 2026 as "today".
REFERENCE_DATE = date(2026, 12, 5)


class Sex(str, Enum):
    female = "f"   # booklet: w / f / F
    male = "m"
    unknown = "unknown"


class Section(str, Enum):
    """Printed page header the row sits under (tells the disease even if the entry is shorthand)."""
    dtp_polio = "dtp_polio"        # Diphtherie · Tetanus · Pertussis · Poliomyelitis
    mmr = "mmr"                    # Masern · Mumps · Röteln / Rougeole · Oreillons · Rubéole
    tbe = "tbe"                    # FSME / Encéphalite à tiques
    influenza = "influenza"        # Grippe
    other = "other"                # Andere Impfungen / Autres vaccinations


class Source(str, Enum):
    sticker = "sticker"            # printed product label
    handwritten = "handwritten"
    both = "both"                  # sticker + handwritten note in the same row
    unknown = "unknown"            # placeholder for a row that was not transcribed


class DatePrecision(str, Enum):
    day = "day"
    month = "month"
    year = "year"
    unreadable = "unreadable"


class Flag(str, Enum):
    """Reasons a pharmacist must confirm the row. Never resolve these by guessing."""
    illegible = "illegible"                    # some part cannot be read with certainty
    year_only = "year_only"                    # only a year is written
    patient_reported = "patient_reported"      # "lt. Pat." / "selon patient": not documented
    copied_entry = "copied_entry"              # "recopié" / "übertragen": transcribed from elsewhere
    no_stamp = "no_stamp"                      # no stamp, signature only or nothing
    section_mismatch = "section_mismatch"      # e.g. COVID written on the flu page
    dose_number_noted = "dose_number_noted"    # "1/2", "1re dose", "2." -> series may be incomplete
    unknown_product = "unknown_product"
    possibly_skipped = "possibly_skipped"      # seen in the date column, not transcribed
    implausible_date = "implausible_date"      # age at dose / vaccine not yet available: misread?
    corrected = "corrected"                    # something in the row is struck through: which value counts?


class Alternative(BaseModel):
    text: str
    p: float


class FieldConfidence(BaseModel):
    """Uncertainty of one read-out field.

    p_model: probability of the least certain token in the value, from the vision model's
             own token probabilities (1.0 = no doubt about any character).
    weakest: that token, and alternatives: what else the model considered for it
             (e.g. "2" p=0.41 vs "?" p=0.38 -> show both to the pharmacist).
    p_check: plausibility / lookup factor from code (date parses and fits between birth and
             today, vaccine found in lookup ...). 1.0 = all checks passed.
    score  : p_model * p_check. needs_review if below REVIEW_BELOW or a note says so.
    """
    p_model: Optional[float] = None
    weakest: Optional[str] = None
    alternatives: list[Alternative] = Field(default_factory=list)
    p_check: float = 1.0
    score: Optional[float] = None
    needs_review: bool = False
    notes: list[str] = Field(default_factory=list)


REVIEW_BELOW = 0.90  # first guess; calibrate on data/augmented variants


class Patient(BaseModel):
    last_name: Optional[str] = None
    first_name: Optional[str] = None
    date_of_birth_raw: Optional[str] = None
    date_of_birth: Optional[date] = None
    sex: Sex = Sex.unknown
    postcode: Optional[str] = None
    city: Optional[str] = None
    canton: Optional[str] = Field(None, description="2-letter code, derived from postcode/city")
    allergies_raw: Optional[str] = None
    confidence: dict[str, FieldConfidence] = Field(default_factory=dict)

    @computed_field
    @property
    def age_years(self) -> Optional[int]:
        """Completed years on REFERENCE_DATE."""
        if not self.date_of_birth:
            return None
        d, r = self.date_of_birth, REFERENCE_DATE
        return r.year - d.year - ((r.month, r.day) < (d.month, d.day))


class Entry(BaseModel):
    photo: int = 0                             # upload order, 0-based (photo 0 = pages 1-2)
    page: int                                  # 2 * photo + 1 (left) or + 2 (right)
    row: int                                   # 1-based, top to bottom within the page
    section: Section
    date_raw: Optional[str] = None             # exactly as written, e.g. "5.11.93"
    date_iso: Optional[date] = None            # first day of month/year if precision is coarser
    date_precision: DatePrecision = DatePrecision.unreadable
    date_other_readings: list[str] = Field(default_factory=list)  # e.g. "01.09.1977 (no dots written)"
    source: Source
    vaccine_raw: Optional[str] = None          # as written / printed, e.g. "DiTePer + Polio"
    brand_raw: Optional[str] = None            # product name on the sticker / brand column, e.g. "Prevenar 13"
    crossed_out: Optional[str] = None          # struck-through text in the row, e.g. "06.05.2023"
    product: Optional[str] = None              # brand if identifiable, e.g. "Boostrix"
    vaccine_code: Optional[str] = None         # normalised code, see VACCINE_CODES
    lot: Optional[str] = None
    expiry_raw: Optional[str] = None           # sticker "EXP:" -- NOT the vaccination date
    dose_note: Optional[str] = None            # "1/2", "1re dose", "Booster", "Auffrischung"
    stamp: Optional[str] = None                # "stamp", "signature_only", "none"
    flags: list[Flag] = Field(default_factory=list)
    confidence: dict[str, FieldConfidence] = Field(default_factory=dict)


class Booklet(BaseModel):
    booklet_id: str
    language: str                              # "de" / "fr" (printed pages)
    patient: Patient
    entries: list[Entry]


# Normalised vaccine codes: single source is lookup/vaccine_codes.csv (also says which of
# the 8 case vaccines a code counts for and whether it is a live vaccine).
import csv as _csv
from pathlib import Path as _Path

VACCINE_CODES: dict[str, list[str]] = {
    r["code"]: r["antigens"].split(";")
    for r in _csv.DictReader(open(_Path(__file__).parent / "lookup" / "vaccine_codes.csv", encoding="utf-8"))
}
