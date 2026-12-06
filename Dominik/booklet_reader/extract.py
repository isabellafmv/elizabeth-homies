"""Booklet photo(s) -> Booklet table with per-field uncertainty.

    python extract.py /data/booklets/B4_Furrer_p1-2.jpg /data/booklets/B4_Furrer_p3-4.jpg --id B4

Pass all photos of one booklet, the personal-data page first: its date of birth is
needed to read two-digit years (".81" -> 1981) and to check dates.

Uncertainty per field (schema.FieldConfidence):
  p_model  token probabilities from the vision model (weakest token in the value)
  p_check  checks in code: date parses and fits, vaccine found in lookup, ...
  score    p_model * p_check -> needs_review below REVIEW_BELOW or on a blocking note
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from difflib import SequenceMatcher

import cv2
import httpx
import numpy as np

import dates
from lookup.lookup import match, match_columns, normalise
from schema import (REFERENCE_DATE, REVIEW_BELOW, Alternative, Booklet, DatePrecision, Entry,
                    FieldConfidence, Flag, Patient, Section, Sex, Source)

OLLAMA = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
MODEL = os.environ.get("VLM_MODEL", "qwen3-vl:8b-instruct")
# Model calls sent at once. Only faster if Ollama serves them in parallel too
# (OLLAMA_NUM_PARALLEL >= this); otherwise they queue there and nothing changes.
PARALLEL = max(1, int(os.environ.get("VLM_PARALLEL", "4")))

S = {"type": "string"}
SN = {"type": ["string", "null"]}
MAX_PAGES = 3   # pages one photo can show: a fold-out booklet opens to three
FORMAT = {
    "type": "object",
    # One to three pages per photo (a cover, an open booklet, a fold-out), max 12 rows each:
    # generation is constrained by this schema, so the model cannot loop on empty pages / rows
    # until it is cut off.
    "properties": {"pages": {"type": "array", "minItems": 1, "maxItems": MAX_PAGES, "items": {
        "type": "object",
        "properties": {
            "page_number": {"type": ["integer", "null"]},
            "section_title": S,
            "rows": {"type": "array", "maxItems": 12, "items": {
                "type": "object",
                "properties": {
                    "date_as_written": S,
                    "vaccine_as_written": S,
                    "brand": SN,
                    "source": {"type": "string", "enum": ["sticker", "handwritten", "both"]},
                    "lot": SN,
                    "sticker_expiry": SN,
                    "dose_note": SN,
                    "stamp": {"type": "string", "enum": ["stamp", "signature_only", "none"]},
                    # Which fields hold a character the model could not read ("?"): one
                    # yes/no per row made an unreadable lot send a clean date and vaccine to review.
                    "unreadable": {"type": "array", "maxItems": 5, "items": {
                        "type": "string", "enum": ["date", "vaccine", "brand", "lot", "dose_note"]}},
                    "ticked_columns": {"type": "array", "maxItems": 12, "items": S},
                },
                "required": ["date_as_written", "vaccine_as_written", "brand", "source",
                             "stamp", "unreadable", "ticked_columns"]}},
        },
        "required": ["section_title", "rows"]}}},
    "required": ["pages"],
}

PROMPT = """This photo shows a Swiss vaccination booklet (German or French). Transcribe it exactly.
Count the pages in the photo first: usually an open booklet with two pages, but it can be a
single page (a cover) or a fold-out with three pages side by side. Return one page object per
page, from left to right. Each row belongs only to the page it is printed on: never copy a row
to another page. For each page give its own printed section title (if a page holds several
tables, the title of its first table) and every filled table row from top to bottom, all tables
of the page included. Skip empty rows. The personal-data page (titled "Impfausweis",
"Persönliche Angaben" or "Données personnelles": name, birth date, address) has no
vaccination table: return it with rows: []. Tuberculin skin tests ("Tuberkulinproben",
"Tests tuberculiniques", Moro, Mantoux) are not vaccinations: skip their rows (the BCG
vaccination is one: keep it).
- date_as_written: the date in the Datum/Date column exactly as written. Do not reformat.
  If a date is struck through and a new date written next to it, give only the new date here.
- vaccine_as_written: the vaccine or disease as written in the vaccine / "Impfung gegen" /
  "Vaccination against" cell, exactly as written, including any handwritten remark in that
  cell (e.g. "lt. Pat.", "recopié", "(Reise)").
- brand: the product name printed on the sticker or written in the brand / "Handelsname"
  column (e.g. "Prevenar 13", "Boostrix", "Twinrix Adult"), without the lot. null if none.
- lot: the lot / Ch.-B. number if present.
- sticker_expiry: the "EXP:" value on the sticker. It is NOT the vaccination date.
- dose_note: dose numbering or remarks like "1/2", "1re dose", "2.", "Booster", "Auffrischung".
- stamp: "stamp" if there is a printed stamp, "signature_only" if only a signature, else "none".
- ticked_columns: some booklets have one column per disease (Tetanus, Diphtherie, Pneumokokken,
  Masern ...) and mark the vaccination with a cross (X) in those columns, often continuing on
  the facing page. List the printed header of every column crossed in this row. A row that runs
  across both pages (date on the left, crosses on the right) is ONE row: report it once, on the
  page with the date. Use [] if the booklet has no such columns.
- If a field is not in the row at all (no lot, no dose note ...), use null.
- If a character is there but cannot be read with certainty, write "?" in its place. Never
  guess a character.
- unreadable: the fields of this row in which you wrote "?" (date, vaccine, brand, lot,
  dose_note); [] if you could read every character of them. A stamp, a signature or a
  table line crossing the row does not make a field unreadable.
- Handwritten abbreviations are common, e.g. DiTePer, DiTe, DTPa, dT, Td, IPV, Polio, MMR,
  ROR, FSME. Copy them letter by letter."""

# Personal-data page: own call, keys named after the printed labels so the model maps
# "Name" to the surname (with "last_name" it left the surname empty every time).
PATIENT_KEYS = {  # our field -> JSON key the model fills
    "last_name": "Name", "first_name": "Vorname", "date_of_birth": "Geburtsdatum",
    "sex": "Geschlecht", "street": "Adresse_Strasse", "postcode_city": "Adresse_PLZ_Ort",
    "allergies": "Allergien",
}
PATIENT_FORMAT = {
    "type": "object",
    "properties": {"found": {"type": "boolean"}, **{k: SN for k in PATIENT_KEYS.values()}},
    "required": ["found", *PATIENT_KEYS.values()],
}
PATIENT_PROMPT = """This photo shows a Swiss vaccination booklet. Find the personal-data page
("Persönliche Angaben" / "Données personnelles", or a cover titled "Impfausweis" /
"Certificat de vaccination" with Name, Vorname, Geburtsdatum). Only that page counts: a name or birth date
on a sticker or in the header of a vaccination-table page does not. If the personal-data page
is not in the photo, set found=false and everything else null. Otherwise copy each handwritten value exactly as written, next to
its printed label (German / French):
- Name: value next to "Name" / "Nom" (the surname)
- Vorname: value next to "Vorname" / "Prénom"
- Geburtsdatum: value next to "Geburtsdatum" / "Date de naissance", exactly as written
- Geschlecht: value next to "Geschlecht" / "Sexe", exactly as written (e.g. w, m, f)
- Adresse_Strasse: first address line (street and number)
- Adresse_PLZ_Ort: second address line (postcode and town)
- Allergien: text in the "Allergien / Allergies" box, or null if empty
If a character cannot be read with certainty, write "?" in its place. Never guess."""

# Skipped-row check: a second, much simpler pass that only reads the Date column.
DATES_FORMAT = {
    "type": "object",
    "properties": {"pages": {"type": "array", "minItems": 1, "maxItems": MAX_PAGES, "items": {
        "type": "object",
        "properties": {"rows": {"type": "array", "maxItems": 12, "items": {
            "type": "object",
            # Order matters (generated in this order): the whole cell first, then whether
            # something in it is struck through, then the valid date.
            "properties": {"date_cell": S, "date_struck_through": {"type": "boolean"}, "date_as_written": S,
                           "vaccine_first_word": S},
            "required": ["date_cell", "date_struck_through", "date_as_written", "vaccine_first_word"]}}},
        "required": ["rows"]}}},
    "required": ["pages"],
}
DATES_PROMPT = """This photo shows pages of a Swiss vaccination booklet: usually two, but it can be a
single page or a fold-out with three pages side by side. For each page (from left to right),
go down its vaccination tables and list EVERY filled row, top to bottom. Skip tuberculin skin
tests (Tuberkulinproben, Moro, Mantoux): they are not vaccinations. For each row give only:
- date_cell: EVERYTHING written in the Datum/Date cell, line by line, separated by " / ".
  Include text that is struck through (a line drawn through it): a corrected cell can hold
  an old, crossed-out date and a new date.
- date_struck_through: true if any text in the Date cell has a line drawn through it.
- date_as_written: the date in the Datum/Date cell exactly as written ("?" for unreadable
  characters, "" if the cell is empty but the row has a vaccine). If a date is struck
  through and a new date written next to it, give only the new date.
- vaccine_first_word: the first word of the vaccine cell
Do not skip any filled row. Do not list empty rows. A page without a vaccination table
(the personal-data page) has rows: []."""

# One page cut out of a fold-out photo (split_pages): exactly one page object.
ONE_PAGE = """This image shows ONE page of a Swiss vaccination booklet (German or French). If it was
cut out of a photo of the opened booklet, a narrow strip at its left or right edge may belong
to the neighbouring page; ignore anything there. Return exactly one page object."""


def _one_page(fmt: dict) -> dict:
    out = json.loads(json.dumps(fmt))
    out["properties"]["pages"]["minItems"] = out["properties"]["pages"]["maxItems"] = 1
    return out


PAGE_FORMAT = _one_page(FORMAT)
PAGE_PROMPT = ONE_PAGE + """ Transcribe it exactly: its printed section title (if the page holds several
tables, the title of its first table) and every filled table row from top to bottom, all
tables of the page included. Skip empty rows. A personal-data page (titled "Impfausweis",
"Persönliche Angaben" or "Données personnelles": name, birth date, address) has no
vaccination table: return it with rows: []. Tuberculin skin tests ("Tuberkulinproben",
"Tests tuberculiniques", Moro, Mantoux) are not vaccinations: skip their rows (the BCG
vaccination is one: keep it).
""" + PROMPT[PROMPT.index("- date_as_written"):]
DATES_PAGE_FORMAT = _one_page(DATES_FORMAT)
DATES_PAGE_PROMPT = ONE_PAGE + """ Go down its vaccination tables and list EVERY filled row, top to
bottom. Skip tuberculin skin tests (Tuberkulinproben, Moro, Mantoux): they are not
vaccinations. For each row give only:
""" + DATES_PROMPT[DATES_PROMPT.index("- date_cell"):]

PERSONAL_PAGE = re.compile(r"impfausweis|certificat de vaccination|persönliche|données personnelles|"
                           r"dati personali|personal data", re.I)

SECTIONS = [
    (r"diphth|dipht|tetan|tétan|pertuss|coqueluche|polio|kinderlähm", Section.dtp_polio),
    (r"masern|rougeole|morbillo|mumps|röteln|rubéole", Section.mmr),
    (r"fsme|frühsommer|encéphalite|encefalite|tbe", Section.tbe),
    (r"grippe|influenza", Section.influenza),
    (r"andere|autres|altre", Section.other),
]

# --- photos (kept in memory only) ------------------------------------------------------

LOW_RES = 1000            # long side in px below which dates are always sent to review
SECOND_READ_SIDE = 2000   # the second date reading sees the photo enlarged to this long side


@dataclass
class Photo:
    """One image the model reads: an uploaded photo, or one page cut out of it (fold-out)."""
    name: str
    data: bytes   # JPEG / PNG bytes; never written to disk
    width: int
    height: int
    origin: int = 0          # index of the uploaded photo it comes from (what the app shows)
    single: bool = False     # one page cut out of a photo of several pages (split_pages)
    detail: int = 0          # long side in source pixels before any enlarging (LOW_RES check)


MAX_SIDE = 2048   # phone photos (~4000 px) are scaled down to this: 5-10x faster, same detail as the pack photos

# Crop to the booklet: a photo of a booklet lying on a dark table can be half table. Cropping
# gives the model fewer image tokens (faster) and, for large photos, more detail on the booklet
# after the MAX_SIDE scaling. Only when the booklet clearly stands out; otherwise nothing changes.
CROP_KEEP_MAX = 0.70      # crop (margin included) keeps more than this share: too little gained,
                          # the photo is passed on unchanged (the pack photos B1-B5 among them)
CROP_KEEP_MIN = 0.10      # booklet found covers less than this: not sure what was found, no crop
CROP_CONTRAST = 40        # grey levels between booklet and background, at least
CROP_MARGIN = 0.03        # kept around the booklet, share of the photo's width / height


def booklet_box(im: np.ndarray) -> tuple[int, int, int, int] | None:
    """(x0, y0, x1, y1) of the booklet on a clearly darker background (with a margin), or
    None: no crop. Only when the crop keeps at most CROP_KEEP_MAX of the photo."""
    found = booklet_outline(im)
    return found[1] if found else None


def booklet_outline(im: np.ndarray) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int] | None] | None:
    """(tight box, crop box or None) of the booklet on a clearly darker background, or None if
    it does not clearly stand out. Bright paper against a dark surface (Otsu threshold); every
    large bright region counts (a fold-out's panels, a shadowed fold), and nearly no bright
    pixel may lie outside. The crop box adds CROP_MARGIN and is None when it would keep more
    than CROP_KEEP_MAX of the photo (too little gained)."""
    h, w = im.shape[:2]
    s = 600 / max(h, w)
    small = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else im
    s = min(s, 1.0)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = max(3, int(0.015 * max(gray.shape)))
    kernel = np.ones((k, k), np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel), cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = gray.shape[0] * gray.shape[1]
    big = [c for c in contours if cv2.contourArea(c) >= 0.02 * area]
    if not big:
        return None
    x0, y0 = min(cv2.boundingRect(c)[0] for c in big), min(cv2.boundingRect(c)[1] for c in big)
    x1 = max(cv2.boundingRect(c)[0] + cv2.boundingRect(c)[2] for c in big)
    y1 = max(cv2.boundingRect(c)[1] + cv2.boundingRect(c)[3] for c in big)
    inside = np.zeros_like(mask, bool)
    inside[y0:y1, x0:x1] = True
    if inside.sum() < CROP_KEEP_MIN * area or inside.all():   # nothing found, or nothing around it
        return None
    if (mask[~inside] > 0).sum() > 0.01 * area:      # bright content outside: would be cut off
        return None
    if float(gray[inside].mean()) - float(gray[~inside].mean()) < CROP_CONTRAST:
        return None

    def full(a, b, c, d):   # back to the photo's own pixels
        return int(a / s), int(b / s), min(w, int(np.ceil(c / s))), min(h, int(np.ceil(d / s)))
    tight = full(x0, y0, x1, y1)
    mx, my = int(CROP_MARGIN * gray.shape[1]), int(CROP_MARGIN * gray.shape[0])
    x0, y0 = max(0, x0 - mx), max(0, y0 - my)
    x1, y1 = min(gray.shape[1], x1 + mx), min(gray.shape[0], y1 + my)
    return tight, (None if (x1 - x0) * (y1 - y0) > CROP_KEEP_MAX * area else full(x0, y0, x1, y1))


# Fold-outs: three pages side by side are too much for one reading (each page gets about a
# third of the pixels; the model mixes up the tables and drops rows). They are cut into pages,
# each read on its own, enlarged. Ordinary two-page spreads stay whole: rows can run across
# both pages there (dates left, crosses right), and they read well as they are.
PAGE_ASPECT = 0.70        # width / height of one booklet page (Swiss booklets: A6 portrait)
SPLIT_FROM = 3            # pages side by side from which a photo is cut into pages
PAGE_SIDE = 1600          # a cut-out page is enlarged to this long side (at most 2.5x)
PAGE_OVERLAP = 0.015      # share of the booklet width kept beyond each fold


def page_count(tight: tuple[int, int, int, int]) -> int:
    """Pages side by side in a booklet outline, from its shape (pages are portrait, PAGE_ASPECT)."""
    x0, y0, x1, y1 = tight
    return round((x1 - x0) / (y1 - y0) / PAGE_ASPECT) if y1 > y0 else 0


def split_pages(im: np.ndarray, tight: tuple[int, int, int, int]) -> list[tuple[int, int]]:
    """x ranges of the pages of a booklet whose outline (tight) was found, or [] when it is not
    a fold-out. The page count comes from the outline's shape (pages are portrait, PAGE_ASPECT);
    each fold is placed at the column with the least ink near its expected place."""
    x0, y0, x1, y1 = tight
    bw = x1 - x0
    n = page_count(tight)
    if not SPLIT_FROM <= n <= MAX_PAGES:
        return []
    s = min(1.0, 1200 / bw)
    g = cv2.cvtColor(cv2.resize(im[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    H, W = g.shape
    ink = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    prof = (ink[int(0.1 * H):int(0.9 * H)] > 0).mean(axis=0)
    k = max(3, W // 100)
    prof = np.convolve(prof, np.ones(k) / k, mode="same")
    cuts = []
    for i in range(1, n):
        c, r = int(i * W / n), int(0.06 * W)
        cuts.append(c - r + int(np.argmin(prof[c - r:c + r])))
    xs = [0] + [int(c / s) for c in cuts] + [bw]
    ov = int(PAGE_OVERLAP * bw)
    return [(x0 + max(0, a - ov), x0 + min(bw, b + ov)) for a, b in zip(xs, xs[1:])]


def _jpeg(im: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()   # drops all EXIF


def _photo(name: str, data: bytes) -> list[Photo]:
    """Decode once and hand the model exactly what a person sees:
    - EXIF rotation applied: phones store photos sideways plus a rotation tag, which the model
      server ignores, so it would read the booklet on its side ("biTePer" for "DiTePer").
    - Cropped to the booklet when it lies on a clearly darker background (booklet_box).
    - A fold-out (three pages side by side) is cut into its pages (split_pages), each
      enlarged to PAGE_SIDE: one image per page.
    - Long side at most MAX_SIDE px.
    Photos that need none of this (pack scans, PDF pages) are passed on byte for byte."""
    buf = np.frombuffer(data, np.uint8)
    im = cv2.imdecode(buf, cv2.IMREAD_COLOR)                    # applies the EXIF rotation
    if im is None:
        raise ValueError(f"{name}: not an image (JPEG or PNG expected; HEIC is not supported)")
    stored = cv2.imdecode(buf, cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    rotated = stored.shape != im.shape or not np.array_equal(stored, im)
    found = booklet_outline(im)
    pages = split_pages(im, found[0]) if found else []
    if pages:
        _, ty0, _, ty1 = found[0]
        my = int(CROP_MARGIN * im.shape[0])
        out = []
        for i, (a, b) in enumerate(pages):
            page = im[max(0, ty0 - my):min(im.shape[0], ty1 + my), a:b]
            detail = max(page.shape[:2])
            k = min(PAGE_SIDE / detail, 2.5)
            page = cv2.resize(page, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
            out.append(Photo(f"{name}#p{i + 1}", _jpeg(page), page.shape[1], page.shape[0], single=True, detail=detail))
        return out
    box = found[1] if found else None
    if box:
        x0, y0, x1, y1 = box
        im = im[y0:y1, x0:x1]
    # One portrait page (a cover photographed on its own): read as exactly one page. Asked for
    # one to three, the model returned the J1 cover as three identical pages.
    single = bool(found) and page_count(found[0]) == 1
    k = MAX_SIDE / max(im.shape[:2])
    if not rotated and not box and k >= 1:
        return [Photo(name, data, im.shape[1], im.shape[0], single=single, detail=max(im.shape[:2]))]
    if k < 1:
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return [Photo(name, _jpeg(im), im.shape[1], im.shape[0], single=single, detail=max(im.shape[:2]))]


def load_photos(items: list[str | bytes]) -> list[Photo]:
    """Images to read, in upload order: file paths (CLI) or raw bytes (API upload: JPEG, PNG or
    PDF). A PDF (a scanned booklet) gives one photo per page, rendered at the resolution of the
    scan it contains; a fold-out photo gives one image per page (Photo.origin: which photo).
    Everything stays in memory."""
    out: list[Photo] = []
    n_photo = 0

    def add(views: list[Photo]) -> None:
        nonlocal n_photo
        for v in views:
            v.origin = n_photo
        out.extend(views)
        n_photo += 1

    for n, p in enumerate(items):
        if isinstance(p, (bytes, bytearray)):
            name, data, is_pdf = f"photo{n + 1}", bytes(p), bytes(p[:5]) == b"%PDF-"
        else:
            name, data, is_pdf = Path(p).name, None, p.lower().endswith(".pdf")
        if not is_pdf:
            add(_photo(name, data if data is not None else Path(p).read_bytes()))
            continue
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf") if data is not None else pymupdf.open(p)
        for i, page in enumerate(doc):
            zoom = 200 / 72
            imgs = page.get_images()
            if imgs:   # scan or photo: keep its own pixel size (no blur, no needless upscaling)
                xref, w = imgs[0][0], imgs[0][2]
                rects = page.get_image_rects(xref)
                if rects and rects[0].width > 0:
                    zoom = min(max(w / rects[0].width, 1.0), 4.0)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
            add(_photo(f"{name}#page{i + 1}", pix.tobytes("png")))
    return out


def enlarged(photo: Photo, long_side: int = SECOND_READ_SIDE) -> bytes:
    """Upscaled copy for the second date reading: small digits cover more image patches."""
    k = long_side / max(photo.width, photo.height)
    if k <= 1.05:
        return photo.data
    im = cv2.imdecode(np.frombuffer(photo.data, np.uint8), cv2.IMREAD_COLOR)
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    return cv2.imencode(".png", im)[1].tobytes()


# --- model call ------------------------------------------------------------------------


def call_model(image: bytes, model: str, prompt: str = PROMPT, fmt: dict = FORMAT) -> tuple[str, list[dict]]:
    img = base64.b64encode(image).decode()
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=900, json={
        "model": model, "stream": False, "think": False, "format": fmt,
        "logprobs": True, "top_logprobs": 5,
        "options": {"temperature": 0, "num_ctx": 16384, "num_predict": 4096},
        "messages": [{"role": "user", "content": prompt, "images": [img]}],
    })
    r.raise_for_status()
    body = r.json()
    content = body["message"].get("content", "")
    if not content.strip():
        raise RuntimeError(f"empty answer from {model}; use an instruct (non-thinking) model")
    return content, body.get("logprobs") or []


# --- JSON value spans + token alignment ------------------------------------------------


def value_spans(s: str) -> dict[tuple, tuple[int, int]]:
    """Char span of every leaf value in a JSON text, keyed by path ('pages', 0, 'rows', 2, 'lot')."""
    out: dict[tuple, tuple[int, int]] = {}

    def ws(i):
        while i < len(s) and s[i] in " \t\r\n":
            i += 1
        return i

    def string_end(i):  # i at opening quote -> index of closing quote
        j = i + 1
        while s[j] != '"':
            j += 2 if s[j] == "\\" else 1
        return j

    def val(i, path):
        i = ws(i)
        c = s[i]
        if c == "{":
            i = ws(i + 1)
            if s[i] == "}":
                return i + 1
            while True:
                j = string_end(i)
                key = json.loads(s[i:j + 1])
                i = ws(j + 1) + 1                      # skip ':'
                i = ws(val(i, path + (key,)))
                if s[i] == "}":
                    return i + 1
                i = ws(i + 1)                          # skip ','
        if c == "[":
            i, k = ws(i + 1), 0
            if s[i] == "]":
                return i + 1
            while True:
                i = ws(val(i, path + (k,)))
                k += 1
                if s[i] == "]":
                    return i + 1
                i = ws(i + 1)
        if c == '"':
            j = string_end(i)
            out[path] = (i + 1, j)
            return j + 1
        m = re.compile(r"-?[0-9.eE+]+|true|false|null").match(s, i)
        out[path] = (i, m.end())
        return m.end()

    val(0, ())
    return out


class TokenConfidence:
    def __init__(self, content: str, tokens: list[dict]):
        self.content = content
        self.ok = bool(tokens)
        try:
            self.spans = value_spans(content)
        except (IndexError, ValueError, AttributeError):
            self.spans, self.ok = {}, False
        # char index -> byte offset, so token byte ranges can be compared with value spans
        self.byte_at = [0]
        for ch in content:
            self.byte_at.append(self.byte_at[-1] + len(ch.encode()))
        self.toks, pos = [], 0
        for t in tokens:
            b = bytes(t.get("bytes") or t["token"].encode())
            self.toks.append((pos, pos + len(b), t))
            pos += len(b)
        if pos != self.byte_at[-1]:
            self.ok = False   # tokens do not reproduce the text: no token-level confidence

    def field(self, path: tuple, keep=None) -> FieldConfidence:
        if not self.ok or path not in self.spans:
            return FieldConfidence(notes=["no token probabilities"] if not self.ok else [])
        cs, ce = self.spans[path]
        bs, be = self.byte_at[cs], self.byte_at[ce]
        if bs == be:   # empty string: use the token holding the closing quote
            bs, be = max(bs - 1, 0), be + 1
        toks = [t for s, e, t in self.toks if s < be and e > bs]
        if keep:
            kept = [t for t in toks if keep(t["token"])]
            toks = kept or toks
        if not toks:
            return FieldConfidence()
        weakest = min(toks, key=lambda t: t["logprob"])
        alts = [Alternative(text=a["token"], p=round(math.exp(a["logprob"]), 3))
                for a in weakest.get("top_logprobs", [])
                if a["token"] != weakest["token"] and math.exp(a["logprob"]) >= 0.02][:3]
        return FieldConfidence(p_model=round(math.exp(weakest["logprob"]), 3),
                               weakest=weakest["token"], alternatives=alts)


# --- parsing + checks --------------------------------------------------------------------


def finish(fc: FieldConfidence, p_check: float = 1.0, notes=(), force_review=False) -> FieldConfidence:
    fc.p_check = round(p_check, 3)
    fc.notes += list(notes)
    fc.score = round((fc.p_model if fc.p_model is not None else 1.0) * p_check, 3)
    fc.needs_review = force_review or fc.score < REVIEW_BELOW
    return fc


# Swiss cities seen in booklets -> canton. Only a hint: the pharmacy's canton is what counts.
CITY_CANTON = {"zürich": "ZH", "zurich": "ZH", "winterthur": "ZH", "bern": "BE", "biel": "BE", "thun": "BE",
               "neuchâtel": "NE", "neuchatel": "NE", "la chaux-de-fonds": "NE", "brig": "VS", "sion": "VS",
               "sierre": "VS", "visp": "VS", "lausanne": "VD", "vevey": "VD", "montreux": "VD", "genève": "GE",
               "geneve": "GE", "basel": "BS", "luzern": "LU", "st. gallen": "SG", "fribourg": "FR",
               "tafers": "FR", "lugano": "TI", "bellinzona": "TI", "chur": "GR", "aarau": "AG", "zug": "ZG", "solothurn": "SO"}


def build_patient(raw: dict, tc: TokenConfidence) -> Patient:
    """raw = model answer keyed by printed labels (PATIENT_KEYS)."""
    pt = {ours: raw.get(theirs) for ours, theirs in PATIENT_KEYS.items()}

    class _TC:  # map our field names onto the model's JSON keys for token confidence
        @staticmethod
        def field(path, keep=None):
            return tc.field((PATIENT_KEYS[path[-1]],), keep)
    path = ()
    conf = {}
    dob_raw = pt.get("date_of_birth")
    dob, prec, p, notes, _ = dates.resolve(dob_raw, None)
    if dob and prec != DatePrecision.day:
        dob = None
    conf["date_of_birth"] = finish(_TC.field(path + ("date_of_birth",)), p, notes, prec != DatePrecision.day)
    sex_raw = (pt.get("sex") or "").strip().lower()
    sex = Sex.female if sex_raw in {"w", "f", "weiblich", "féminin", "femme"} else \
        Sex.male if sex_raw in {"m", "männlich", "masculin", "homme"} else Sex.unknown
    conf["sex"] = finish(_TC.field(path + ("sex",)), 1.0 if sex != Sex.unknown else 0.0,
                         [] if sex != Sex.unknown else [f"sex not recognised: {sex_raw!r}"])
    pc = pt.get("postcode_city") or ""
    m = re.search(r"\b(\d{4})\s+(.+)", pc)
    postcode, city = (m.group(1), m.group(2).strip()) if m else (None, pc.strip() or None)
    canton = CITY_CANTON.get((city or "").lower())
    conf["postcode_city"] = finish(_TC.field(path + ("postcode_city",)), 1.0 if canton else 0.5,
                                   [] if canton else ["canton not derived: confirm"], not canton)
    for k in ("last_name", "first_name"):
        missing = not (pt.get(k) or "").strip()
        conf[k] = finish(_TC.field(path + (k,)), 0.0 if missing else 1.0,
                         ["not read: fill in by hand"] if missing else [])
    pt["allergies"] = clean_optional(pt.get("allergies"))
    conf["allergies"] = finish(_TC.field(path + ("allergies",)))
    if dob is None:
        conf["date_of_birth"].notes.append("date of birth missing: age and date checks impossible")
        conf["date_of_birth"].needs_review = True
    return Patient(last_name=pt.get("last_name"), first_name=pt.get("first_name"),
                   date_of_birth_raw=dob_raw, date_of_birth=dob, sex=sex, postcode=postcode,
                   city=city, canton=canton, allergies_raw=pt.get("allergies"), confidence=conf)


def clean_optional(v: str | None) -> str | None:
    """'?', '', '-' for an optional field mean 'not there', not 'unreadable'."""
    if v is None or v.strip() in {"", "?", "-", "--", "n/a", "null"}:
        return None
    return v.strip()


def build_entry(row: dict, photo: int, page_no: int, row_no: int, section: Section, path: tuple,
                tc: TokenConfidence, dob: date | None) -> Entry:
    row = dict(row)
    for k in ("lot", "sticker_expiry", "dose_note", "brand"):
        row[k] = clean_optional(row.get(k))
    if row["lot"]:
        row["lot"] = LOT_PREFIX.sub("", row["lot"]) or None
    brand = row["brand"]
    if brand:   # the lot sometimes comes along: "Prevenar 13 Lot: FK61786"
        brand = re.split(r"\b(?:lot|ch\.?-?b\.?|exp)\b", brand, maxsplit=1, flags=re.I)[0].strip(" :,;") or None
    flags: set[Flag] = set()
    conf: dict[str, FieldConfidence] = {}
    date_raw, vac_raw = row.get("date_as_written"), row.get("vaccine_as_written")
    expiry = row.get("sticker_expiry")
    vac_only = vac_raw
    # Brand and the "vaccination against" text are read separately; the lookup sees both
    # ("Pneumococcal" + "Prevenar 13" -> PCV13). Names pointing to different vaccines lower
    # the score in the lookup.
    if brand and normalise(brand) not in normalise(vac_raw or ""):
        vac_raw = f"{vac_raw} {brand}".strip() if vac_raw else brand

    m = match(vac_raw, section.value)
    ticks = [t.strip() for t in row.get("ticked_columns") or [] if t and t.strip()]
    if ticks:
        mc = match_columns(ticks)
        if mc.code and m.method in {"none", "fuzzy"}:
            m = mc        # generic sticker ("Impfstoff ✖"): the crosses say which vaccine
            vac_raw = f"{vac_raw or ''} [crosses: {', '.join(ticks)}]".strip()
        elif mc.code and m.code and not m.code.startswith(mc.code):   # PCV13 fits a PCV tick
            m.notes.append(f"crossed columns say {mc.code}: check which is right")
            m.score = min(m.score, 0.5)
    # Date rules: all readings (incl. dots left out), checked against birth date and vaccine.
    dt, prec, p, notes, others = dates.resolve(date_raw, dob, m.code, expiry)
    if dob is None:
        notes.append("no date of birth: dates not checked against birth")
    conf["date"] = finish(tc.field(path + ("date_as_written",)), p, notes,
                          prec != DatePrecision.day or bool(others))
    if prec == DatePrecision.year:
        flags.add(Flag.year_only)
    if any("usual minimum" in n or "usual maximum" in n or "did not exist" in n for n in notes) and p < 0.5:
        flags.add(Flag.implausible_date)

    alias_bits = (m.matched or "").lower()
    keep = (lambda tok: (x := re.sub(r"[^0-9a-zà-ÿ]", "", tok.lower())) != "" and x in alias_bits) \
        if m.matched else None
    # Token probabilities of the field the matched name came from (brand or vaccine cell).
    alias = normalise(m.matched or "")
    in_brand = bool(brand and alias and alias in normalise(brand))
    in_vac = bool(alias and alias in normalise(vac_only or ""))
    fields = [f for f, use in (("vaccine_as_written", in_vac or not in_brand), ("brand", in_brand)) if use]
    fcs = [tc.field(path + (f,), keep) for f in fields]
    fc = min(fcs, key=lambda c: c.p_model if c.p_model is not None else 1.0)
    conf["vaccine"] = finish(fc, m.score, [f"lookup: {m.method}"] + m.notes, m.method in {"fuzzy", "none", "columns"})
    if m.method == "none":
        flags.add(Flag.unknown_product)
    if any(n.startswith("section_mismatch") for n in m.notes):
        flags.add(Flag.section_mismatch)
        conf["vaccine"].needs_review = True

    for key, field in [("source", "source"), ("lot", "lot"), ("expiry", "sticker_expiry"),
                       ("dose_note", "dose_note"), ("stamp", "stamp")]:
        conf[key] = finish(tc.field(path + (field,)))

    text = f"{vac_raw or ''} {row.get('dose_note') or ''}"
    # Unreadable characters, per field: only the field concerned goes to review. An older
    # answer format ("illegible": true for the row) still sends both.
    bad = set(row.get("unreadable") or []) | ({"date", "vaccine"} if row.get("illegible") else set())
    bad_date = "date" in bad or "?" in (date_raw or "")
    bad_vac = bool(bad & {"vaccine", "brand"}) or "?" in (vac_raw or "")
    if bad_date or bad_vac:
        flags.add(Flag.illegible)
    for field, unread in (("date", bad_date), ("vaccine", bad_vac)):
        if unread:
            conf[field].needs_review = True
            conf[field].notes.append("a character could not be read")
    if "lot" in bad or "?" in (row.get("lot") or ""):
        conf["lot"].needs_review = True
        conf["lot"].notes.append("a character could not be read")
    if re.search(r"lt\.?\s*pat|laut pat|selon (le )?patient|sec\. paziente", text, re.I):
        flags.add(Flag.patient_reported)
    if re.search(r"recopi|übertrag|kopie|copia", text, re.I):
        flags.add(Flag.copied_entry)
    if row.get("stamp") in {"signature_only", "none"}:
        flags.add(Flag.no_stamp)
    if row.get("dose_note") or re.search(r"\b\d\s*/\s*\d\b|1re|2e|\b\d\.\s*$", text):
        flags.add(Flag.dose_number_noted)
    if flags & {Flag.patient_reported, Flag.copied_entry}:
        for k in ("date", "vaccine"):
            conf[k].needs_review = True

    src = row.get("source") or "handwritten"
    return Entry(photo=photo, page=page_no, row=row_no, section=section, date_raw=date_raw, date_iso=dt,
                 date_precision=prec, date_other_readings=others, source=Source(src), vaccine_raw=vac_raw,
                 brand_raw=brand, product=m.product,
                 vaccine_code=m.code, lot=row.get("lot"), expiry_raw=expiry,
                 dose_note=row.get("dose_note"), stamp=row.get("stamp"),
                 flags=sorted(flags, key=lambda f: f.value), confidence=conf)


DATE_LIKE = re.compile(r"(^|\D)[0-9?]{1,2}\s*[./\-]\s*[0-9?]{1,2}\s*[./\-]\s*[0-9?]{2,4}|(^|\D)(19|20)\d\d(\D|$)")


def is_noise(row: dict, personal_page: bool = False, dob: date | None = None) -> bool:
    """Not a vaccination row, e.g. the model turned name/address lines into rows.
    - no vaccine text and nothing date-like, or
    - a tuberculin skin test (Moro, Mantoux), or
    - on the personal-data page, or dated on the birth date, and no vaccine recognised."""
    vac = (row.get("vaccine_as_written") or "").strip()
    date_ = (row.get("date_as_written") or "").strip()
    if not vac and not DATE_LIKE.search(date_):
        return True
    # The vaccine cell decides; the brand only if the cell is empty. Its stamp ("BCG Freiburg,
    # Tuberkulose-Liga") must not turn a Moro test into a BCG vaccination, nor the other way round.
    if is_tuberculin_test(vac or row.get("brand")):
        return True            # tuberculin skin test (Moro, Mantoux): not a vaccination
    on_dob = False
    if dob:
        d, *_ = dates.resolve(date_, None)
        on_dob = d == dob
    if on_dob and match(vac).method == "none":
        return True            # name / address lines carrying the birth date
    # On the personal-data page, keep anything with a real date: a garbled vaccine text
    # ("DTP-Potio") is a misread to flag, not noise to drop.
    return personal_page and not DATE_LIKE.search(date_)


# A title that starts with "Andere" is the page for other vaccinations, even when it names
# examples: "Andere, einfache oder kombinierte Impfungen (Diphtherie, Keuchhusten, ...)".
OTHER_TITLE = re.compile(r"\W*(andere|autres|altre|other)\b", re.I)

# Tuberculin skin tests share the BCG page in older booklets; they are not vaccinations.
TUBERCULIN_TEST = re.compile(r"\b(moro|mantoux|tuberkulin\w*|tuberculin\w*|tine[- ]?test|ppd)\b", re.I)


def is_tuberculin_test(text: str | None) -> bool:
    """A tuberculin skin test row (Moro, Mantoux), not a vaccination: no vaccine is
    recognised in it and it names the test. 'BCG' or 'Tuberkulose' is a vaccine: kept."""
    return bool(text and TUBERCULIN_TEST.search(text) and match(text).code is None)


def section_of(title: str) -> Section:
    if OTHER_TITLE.match(title or ""):
        return Section.other
    for pat, sec in SECTIONS:
        if re.search(pat, title or "", re.I):
            return sec
    return Section.other


def read_patient(photos: list[Photo], model: str) -> Patient:
    """Dedicated call for the personal-data page; tries photos in order until it is found."""
    for ph in photos:
        t = time.time()
        content, tokens = call_model(ph.data, model, PATIENT_PROMPT, PATIENT_FORMAT)
        raw = json.loads(content)
        print(f"  {ph.name} personal data: {time.time() - t:.0f}s, "
              f"{'found' if raw.get('found') else 'not on this photo'}")
        if raw.get("found") and any(raw.get(k) for k in PATIENT_KEYS.values()):
            return build_patient(raw, TokenConfidence(content, tokens))
    return Patient()


def merge_facing(entries: list[Entry]) -> tuple[list[Entry], list[Entry]]:
    """Booklets with one column per disease spread one vaccination over both pages: date and
    a generic sticker ("Impfstoff ✖") on the left, the crosses on the right. The model may
    return that as two rows. Merge them when, on one photo, a left-page row with no
    recognised vaccine and a right-page row without a lot have the same date. Same-day
    vaccinations that are both recognised (DTP + MMR) stay two rows. -> (entries, merged away)"""
    out, gone = list(entries), []
    # Any page with a next page on the same photo (page numbers run on across photos, so a
    # left page is not always odd: cover photo, then a spread on pages 2-3).
    for left in [e for e in entries if not e.vaccine_code and e.date_iso
                 and Flag.illegible not in e.flags]:
        right = next((r for r in out if r.photo == left.photo and r.page == left.page + 1
                      and r.vaccine_code and not r.lot and r.date_iso == left.date_iso
                      and r.date_precision == left.date_precision), None)
        if right is None:
            continue
        out.remove(right)
        gone.append(right)
        left.vaccine_code, left.product = right.vaccine_code, right.product
        left.vaccine_raw = f"{left.vaccine_raw or ''} [facing page: {right.vaccine_raw}]".strip()
        vc = right.confidence["vaccine"]
        vc.notes.append(f"vaccine taken from the facing page (row {right.row}, same date): confirm")
        vc.needs_review = True
        left.confidence["vaccine"] = vc
        left.flags = [f for f in left.flags if f != Flag.unknown_product]
    return out, gone


LOT_PREFIX = re.compile(r"^(lot|ch\.?-?b\.?|ch\.|nr\.?|no\.?)\s*:?\s*", re.I)


def _key(v: str | None, lot: bool = False) -> str:
    v = (v or "").strip()
    return re.sub(r"[^0-9a-z]", "", (LOT_PREFIX.sub("", v) if lot else v).lower())


def mark_facing_copies(left: list[dict], right: list[dict]) -> list[str | None]:
    """The model sometimes copies a row onto the facing page (single-page photos, and spreads
    whose rows run across both pages). A right-page row with the same date as a left-page row
    and the same lot (or, if neither has a lot, the same vaccine text) is such a copy: the same
    vaccine is not given twice on one day. Mark it, keep its crossed columns on the left row.
    -> dates of the copies (so the date check does not report them as skipped)."""
    used, copies = set(), []

    def same_text(r_vac: str, x: dict) -> bool:
        # The copy may be shorter: "Infanrix" on the right for "Infanrix hexa Ch.-B.: A21.." on the left.
        texts = [_key(x.get("vaccine_as_written")), _key(x.get("brand"))]
        return any(t and (t == r_vac or (len(r_vac) >= 4 and t.startswith(r_vac))) for t in texts)

    for r in right:
        d = _key(r.get("date_as_written"))
        lot_r = _key(r.get("lot"), True)
        vac_r = _key(r.get("vaccine_as_written")) or _key(r.get("brand"))
        # Same date and same lot; or the right row has no lot and repeats the left row's vaccine
        # (a table running across both pages: the right half holds only dose and stamp).
        i = next((i for i, x in enumerate(left) if i not in used and d and _key(x.get("date_as_written")) == d
                  and ((lot_r and _key(x.get("lot"), True) == lot_r)
                       or (not lot_r and vac_r and same_text(vac_r, x)))),
                 None)
        if i is None:
            continue
        used.add(i)
        x = left[i]
        x["ticked_columns"] = list(x.get("ticked_columns") or []) + \
            [t for t in r.get("ticked_columns") or [] if t not in (x.get("ticked_columns") or [])]
        r["_copy"] = True
        copies.append(r.get("date_as_written"))
    return copies


def read_photo(ph: Photo, model: str) -> tuple[dict, TokenConfidence]:
    """Main reading of one photo: both pages, every row."""
    t = time.time()
    prompt, fmt = (PAGE_PROMPT, PAGE_FORMAT) if ph.single else (PROMPT, FORMAT)
    content, tokens = call_model(ph.data, model, prompt, fmt)
    tc = TokenConfidence(content, tokens)
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        print(f"  {ph.name}: answer was cut off or not JSON -- retrying once")
        content, tokens = call_model(ph.data, model, prompt, fmt)
        tc = TokenConfidence(content, tokens)
        data = json.loads(content)
    print(f"  {ph.name} ({ph.width}x{ph.height}): {time.time() - t:.0f}s, token probabilities "
          f"{'ok' if tc.ok else 'MISSING'}")
    return data, tc


def read_dates(ph: Photo, model: str) -> dict | None:
    """Second, independent reading of the date column on an enlarged copy (see date_pass)."""
    t = time.time()
    prompt, fmt = (DATES_PAGE_PROMPT, DATES_PAGE_FORMAT) if ph.single else (DATES_PROMPT, DATES_FORMAT)
    content, _ = call_model(enlarged(ph), model, prompt, fmt)
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        print(f"  {ph.name} date check: answer unusable, skipped")
        return None
    print(f"  {ph.name} date check read: {time.time() - t:.0f}s")
    return data


def extract(paths: list[str | bytes], booklet_id: str, model: str = MODEL, raw: dict | None = None) -> Booklet:
    """Photos (paths or bytes, upload order, personal-data page first) -> Booklet. A photo may
    show one page (a cover), two (an open booklet) or three (a fold-out).
    Entry point for the app's adapter: see output.md. Writes nothing, logs no patient data."""
    photos = load_photos(paths)
    # The model calls do not depend on each other (the date of birth is only used in the
    # checks in code below), so send them all at once; the checks then run in order as before.
    t = time.time()
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        f_patient = pool.submit(read_patient, photos, model)
        f_pages = [pool.submit(read_photo, ph, model) for ph in photos]
        f_dates = [pool.submit(read_dates, ph, model) for ph in photos]
        patient = f_patient.result()
        readings = [f.result() for f in f_pages]
        date_readings = [f.result() for f in f_dates]
    if raw is not None:   # CLI --raw only (test booklets): the model's own answers, to debug a reading
        raw.update(photos=[{"name": ph.name, "photo": ph.origin, "sent_px": [ph.width, ph.height],
                            "detail_px": ph.detail} for ph in photos],
                   main=[data for data, _ in readings], dates=date_readings)
    print(f"  model calls: {time.time() - t:.0f}s ({len(photos)} photo(s), up to {PARALLEL} at once)")
    pages_out = []
    for photo, (data, tc) in enumerate(readings):
        for pi, pg in enumerate(data.get("pages", [])):
            pages_out.append((pg, pi, tc, photo))
    # Page numbers come from the upload order, never from file names (the API gets bare
    # images): they run on from photo to photo, left to right, as many pages as each photo
    # shows (two for an open booklet, one for a cover, three for a fold-out).
    n_pages = [max(1, len(data.get("pages", []))) for data, _ in readings]
    first_page = [1 + sum(n_pages[:photo]) for photo in range(len(photos))]

    copies: dict[int, list] = {}
    for photo in range(len(photos)):
        pgs = [pg for pg, _, _, pp in pages_out if pp == photo]
        copies[photo] = []
        for a, b in zip(pgs, pgs[1:]):   # each pair of neighbouring pages
            copies[photo] += mark_facing_copies([r for r in a.get("rows", []) if not r.get("_copy")],
                                                b.get("rows", []))

    entries, seen = [], set()
    for pg, pi, tc, photo in pages_out:
        start = first_page[photo]
        page_no = start + pi
        title = pg.get("section_title", "")
        sec = section_of(title)
        personal = PERSONAL_PAGE.search(title) is not None
        if personal:
            # The personal-data page has no vaccination table. If the model filed rows under
            # its title, they belong to the next page of the same photo (if it shows one).
            sec = Section.other
            page_no = min(start + pi + 1, start + n_pages[photo] - 1)
        rows = [r for r in pg.get("rows", []) if not r.get("_copy")
                and not is_noise(r, personal, patient.date_of_birth)]
        # Same row twice on the same page (model copied it): keep it once.
        uniq = []
        for r in rows:
            k = (page_no, (r.get("date_as_written") or "").strip(), (r.get("vaccine_as_written") or "").strip().lower())
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        rows = uniq
        for ri, row in enumerate(rows):
            entries.append(build_entry(row, photo, page_no, ri + 1, sec, ("pages", pi, "rows", pg["rows"].index(row)),
                                       tc, patient.date_of_birth))
    entries, merged = merge_facing(entries)
    # Second, independent reading of the date column, per photo: catches skipped rows and
    # dates the two readings disagree on.
    page_sections = {e.page: e.section for e in entries}
    for photo, ph in enumerate(photos):
        personal_left = any(pp == photo and pi == 0 and PERSONAL_PAGE.search(pg.get("section_title", ""))
                            for pg, pi, _, pp in pages_out) or photo == 0
        entries += date_pass(ph, photo, date_readings[photo], [e for e in entries if e.photo == photo],
                             [e.date_raw for e in merged if e.photo == photo] + copies.get(photo, []),
                             patient.date_of_birth, personal_left, page_sections,
                             first_page[photo], n_pages[photo])
        # Detail in source pixels (before any enlarging): a page cut out of a photo needs
        # about a page's share of LOW_RES (PAGE_ASPECT of a two-page photo's long side).
        need = LOW_RES * (PAGE_ASPECT if ph.single else 1.0)
        if (ph.detail or max(ph.width, ph.height)) < need:
            for e in entries:
                if e.photo == photo:
                    e.confidence["date"].notes.append(
                        (f"low-resolution page ({ph.detail} px long side before enlarging)" if ph.single
                         else f"low-resolution photo ({ph.width}x{ph.height} px)")
                        + ": check the date in the booklet or take a closer photo")
                    e.confidence["date"].needs_review = True
    for e in entries:
        trust_agreeing_checks(e)
        e.photo = photos[e.photo].origin   # pages cut out of one photo: the uploaded photo's index
    entries.sort(key=lambda e: (e.page, e.row, Flag.possibly_skipped in e.flags))

    text = " ".join(pg.get("section_title", "") for pg, *_ in pages_out).lower()
    lang = "fr" if re.search(r"rougeole|tétanos|autres|grippe saisonni|données", text) else "de"
    return Booklet(booklet_id=booklet_id, language=lang, patient=patient, entries=entries)


# A field the model was unsure of (score below REVIEW_BELOW) although every check in code
# agrees: the date's second, independent reading gave the same day, or the vaccine text is
# exactly a known name. On 39 labelled booklets (488 fields) these made most false alarms
# (16 % of correct fields flagged) and none of the wrong values: the checks catch those.
# Only when that check is the field's ONLY note: a missing birth date, a low-resolution
# photo, a corrected cell, a facing-page vaccine etc. each leave a note and keep the review
# (X2: "1. Okt." for "10. Okt.", both readings wrong, kept by its low-resolution note).
CHECKED_REVIEW_BELOW = 0.60
CHECKED_NOTE = {"date": "second reading agrees", "vaccine": "lookup: exact"}
ROW_REVIEW_FLAGS = {Flag.illegible, Flag.year_only, Flag.patient_reported, Flag.copied_entry,
                    Flag.section_mismatch, Flag.unknown_product, Flag.possibly_skipped,
                    Flag.implausible_date, Flag.corrected}


def trust_agreeing_checks(e: Entry) -> None:
    """Lift the review of a field whose every check agrees, from a model score of
    CHECKED_REVIEW_BELOW up. Two agreeing readings, each at least s, count as
    1 - (1 - s)^2 (0.60 -> 0.84): above the engine's MIN_READ_CONFIDENCE (0.8), so the
    row needs no confirmation either. Below CHECKED_REVIEW_BELOW nothing changes."""
    if set(e.flags) & ROW_REVIEW_FLAGS:
        return
    for field, note in CHECKED_NOTE.items():
        c = e.confidence.get(field)
        if c is None or c.notes != [note] or c.p_check != 1.0 or c.score is None:
            continue
        if not (CHECKED_REVIEW_BELOW <= c.score < REVIEW_BELOW):
            continue
        model = c.score
        c.score = round(1 - (1 - model) ** 2, 3)
        c.needs_review = False
        c.notes.append(f"model unsure ({model:.2f}), every check agrees: no review")


def _digits(raw: str | None) -> str:
    return re.sub(r"\D", "", raw or "")


def same_row_date(a: str | None, b: str | None, dob: date | None) -> bool:
    """Two readings of the same date cell? Equal date, or nearly the same digits
    (the passes may misread differently: "25.8.6" vs "2.5.86")."""
    if (a or "").strip() == (b or "").strip():
        return True
    da, db = dates.resolve(a, dob)[0], dates.resolve(b, dob)[0]
    if da and da == db:
        return True
    xa, xb = _digits(a), _digits(b)
    return bool(xa and xb and SequenceMatcher(None, xa, xb).ratio() >= 0.8)


def _day(raw: str | None, dob: date | None, code: str | None) -> date | None:
    d, prec, *_ = dates.resolve(raw, dob, code)
    return d if prec == DatePrecision.day else None


def compare_dates(e: Entry, raw2: str, dob: date | None):
    """Second reading of the same date cell: disagreement -> review, never a silent pick."""
    c = e.confidence["date"]
    d1, d2 = (e.date_iso if e.date_precision == DatePrecision.day else None), _day(raw2, dob, e.vaccine_code)
    if d1 and d2 and d1 == d2:
        c.notes.append("second reading agrees")
    elif d1 and d2:
        c.notes.append(f"second reading {raw2!r} = {d2:%d.%m.%Y}: the readings disagree, check the photo")
        e.date_other_readings.append(f"{d2:%d.%m.%Y} (second reading)")
        c.p_check, c.score, c.needs_review = round(c.p_check * 0.5, 3), round(c.score * 0.5, 3), True
    elif d1:
        c.notes.append(f"second reading could not read a full date ({raw2!r}): check the photo")
        c.needs_review = True
    elif d2:
        c.notes.append(f"second reading {raw2!r} = {d2:%d.%m.%Y}: check the photo")
        e.date_other_readings.append(f"{d2:%d.%m.%Y} (second reading)")


# Dates inside one Date cell; a 2-digit year must not be the start of another date ("23.07. 24.07.2023").
CELL_DATE = re.compile(r"\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*\d{4}(?!\d)|"
                       r"\d{1,2}\s*[./]\s*\d{1,2}\s*[./]\s*\d{2}(?!\d|\s*[./]\s*\d)|"
                       r"\d{1,2}\.?\s*[^\W\d_]{3,10}\.?\s*\d{4}")


def mark_corrected(r: dict, photo_entries: list[Entry], dob: date | None, page_rows: list[dict]) -> list[Entry]:
    """The second reading saw a struck-through date in a Date cell ("06.05.2023" crossed out,
    "08.05.2023" written below). The main reading often takes the crossed-out date with full
    confidence. Every row of this photo dated with a date from that cell and with the same
    vaccine word is flagged `corrected`; both dates are kept (date_raw = the whole cell,
    crossed_out = the old date). A row holding the old date loses its date: the pharmacist
    picks, nothing is guessed."""
    cell = re.sub(r"\s+", " ", re.sub(r"\s*/\s+", " ", (r.get("date_cell") or "").strip()))
    new_raw = (r.get("date_as_written") or "").strip()
    new_day = dates.resolve(new_raw, dob)[0] if new_raw else None
    found = [(m.group(), dates.resolve(m.group(), dob)[0]) for m in CELL_DATE.finditer(cell)]
    cell_days = {d for _, d in found if d} | ({new_day} if new_day else set())
    old = [raw for raw, d in found if d and d != new_day]
    if new_day is None or new_day not in {d for _, d in found}:
        old = []  # which date is the new one is not known: show the cell, strike nothing
    elif not old:   # the old date has no full date of its own ("23.07." above "24.07. 2023")
        rest = cell
        for raw, d in found:
            rest = rest.replace(raw, " ") if d == new_day else rest
        rest = rest.strip(" /")
        old = [rest] if re.search(r"\d", rest) else []
    word = (r.get("vaccine_first_word") or "").strip().lower()[:6]
    same = [e for e in photo_entries if e.source != Source.unknown and word and word in (e.vaccine_raw or "").lower()]
    # The second reading sometimes folds two neighbouring rows into one "struck" cell
    # ("12.4.99 / 17.5.99" for two FSME doses): it then lists fewer rows than the main reading,
    # and the old and the new date are each the date of a different row. No correction.
    old_days = {d for raw, d in found if d and d != new_day}
    if len(page_rows) < len(photo_entries) and new_day and any(
            a is not b and a.date_iso in old_days and b.date_iso == new_day for a in same for b in same):
        return []
    crossed = " ".join(old) or None
    hits = []
    for e in same:
        if not (e.date_iso in cell_days or (new_raw and same_row_date(e.date_raw, new_raw, dob))):
            continue
        if Flag.corrected not in e.flags:
            e.flags = sorted(set(e.flags) | {Flag.corrected}, key=lambda f: f.value)
        e.crossed_out = crossed
        e.date_other_readings += [f"{x} (crossed out)" for x in old] + \
            ([f"{new_raw} (new date)"] if new_day else [f"{raw} (in a corrected cell)" for raw, d in found if d])
        if e.date_iso and e.date_iso != new_day:
            e.date_iso, e.date_precision = None, DatePrecision.unreadable
        e.date_raw = cell or e.date_raw
        for k in ("date", "vaccine"):
            e.confidence[k].needs_review = True
            e.confidence[k].notes.append(f"date cell corrected ('{cell}', struck through: {crossed or '?'}): "
                                         f"check which date counts")
        hits.append(e)
    return hits


def date_pass(ph: Photo, photo: int, data: dict | None, photo_entries: list[Entry], absorb: list[str | None],
              dob: date | None, personal_left: bool, page_sections: dict[int, Section],
              first_page: int | None = None, n_pages: int = 2) -> list[Entry]:
    """Second pass: the date column read on its own (read_dates, an enlarged copy of the photo).
    - Same row found: compare the two date readings (compare_dates).
    - Row only this pass sees: placeholder row, flag possibly_skipped, score 0, nothing guessed.
    Rows merged or dropped as copies of the facing page (absorb: their dates) are consumed
    without a placeholder. first_page / n_pages: this photo's pages as the main reading
    numbered them (default: two pages per photo)."""
    if data is None:
        return []
    start = 2 * photo + 1 if first_page is None else first_page

    def page_of(pi: int) -> int:   # this pass may count the pages differently: stay on the photo
        return start + min(pi, max(n_pages, 1) - 1)

    handled = {id(r): mark_corrected(r, [e for e in photo_entries if e.page == page_of(pi)], dob,
                                     pg.get("rows", []))
               for pi, pg in enumerate(data.get("pages", [])) for r in pg.get("rows", []) if r.get("date_struck_through")}
    corrected = {id(e) for hits in handled.values() for e in hits}
    # Rows of a corrected cell are settled: neither compared again nor reported as skipped.
    unmatched, absorbers = [e for e in photo_entries if id(e) not in corrected], list(absorb)
    out, seen, n_disagree = [], set(), 0
    for pi, pg in enumerate(data.get("pages", [])):
        for ri, r in enumerate(pg.get("rows", [])):
            raw = (r.get("date_as_written") or "").strip()
            word = (r.get("vaccine_first_word") or "").strip()
            if handled.get(id(r)):
                continue
            if not raw and not word or (pi, raw, word) in seen:
                continue
            seen.add((pi, raw, word))
            if is_tuberculin_test(word):
                continue   # tuberculin skin test (Moro, Mantoux): not a vaccination, not skipped
            m = match(word)
            if dob and raw and dates.resolve(raw, None)[0] == dob and m.method == "none":
                continue   # birth date on the personal-data page
            # Pair with the same row: identical date first, then nearly the same digits.
            hit = next((e for e in unmatched if raw and (e.date_raw or "").strip() == raw), None) \
                or next((e for e in unmatched if raw and _day(raw, dob, e.vaccine_code)
                         and _day(raw, dob, e.vaccine_code) == e.date_iso), None) \
                or next((e for e in unmatched if raw and same_row_date(e.date_raw, raw, dob)), None)
            if hit is None and not raw and word:
                hit = next((e for e in unmatched if word.lower() in (e.vaccine_raw or "").lower()), None)
            if hit is not None:
                unmatched.remove(hit)
                if raw:
                    before = hit.confidence["date"].needs_review
                    compare_dates(hit, raw, dob)
                    n_disagree += hit.confidence["date"].needs_review and not before
                continue
            ab = next((x for x in absorbers if raw and same_row_date(x, raw, dob)), None)
            if ab is not None:
                absorbers.remove(ab)
                continue
            # Right half of a table running across both pages: same date as a left-page row of
            # this photo and the same vaccine word (or none). The same vaccine twice on one day
            # is not a skipped row.
            if pi >= 1 and raw and any(
                    e.page == page_of(pi - 1) and same_row_date(e.date_raw, raw, dob)
                    and (not word or word.lower() in (e.vaccine_raw or "").lower())
                    for e in photo_entries):
                continue
            if not DATE_LIKE.search(raw):
                continue   # no date: a column header or note, not a skipped vaccination
            page = page_of(pi)
            if pi == 0 and personal_left:
                page = page_of(1)   # a cover photo (one page) has no next page: stays on it
            dt, prec, _, dnotes, others = dates.resolve(raw, dob)
            hint = f"first word seen: {word!r}" + (f" (looks like {m.code})" if m.code else "")
            out.append(Entry(
                photo=photo, page=page, row=ri + 1, section=page_sections.get(page, Section.other),
                date_raw=raw or None, date_iso=dt, date_precision=prec, date_other_readings=others,
                source=Source.unknown, vaccine_raw=word or None, flags=[Flag.possibly_skipped],
                confidence={
                    "date": FieldConfidence(score=0.0, needs_review=True,
                                            notes=["row seen in the date column but not transcribed: "
                                                   "read it from the photo"] + dnotes),
                    "vaccine": FieldConfidence(score=0.0, needs_review=True,
                                               notes=["not read: fill in from the photo", hint]),
                }))
    print(f"  {ph.name} date check: {len(out)} possibly skipped row(s), "
          f"{n_disagree} date(s) newly sent to review")
    return out


def write_csv(b: Booklet, path: Path):
    cols = ["booklet_id", "page", "row", "section", "date_raw", "date_iso", "date_precision",
            "date_score", "date_alternatives", "date_other_readings", "vaccine_raw", "vaccine_code", "product",
            "vaccine_score", "source", "lot", "lot_score", "expiry_raw", "dose_note", "stamp",
            "flags", "needs_review", "notes"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for e in b.entries:
            c = e.confidence
            c = {k: c.get(k, FieldConfidence()) for k in ("date", "vaccine", "source", "lot", "expiry",
                                                           "dose_note", "stamp")}
            w.writerow(dict(
                booklet_id=b.booklet_id, page=e.page, row=e.row, section=e.section.value,
                date_raw=e.date_raw, date_iso=e.date_iso, date_precision=e.date_precision.value,
                date_score=c["date"].score,
                date_alternatives=" ".join(f"{a.text}:{a.p}" for a in c["date"].alternatives),
                date_other_readings=" | ".join(e.date_other_readings),
                vaccine_raw=e.vaccine_raw, vaccine_code=e.vaccine_code, product=e.product,
                vaccine_score=c["vaccine"].score, source=e.source.value, lot=e.lot,
                lot_score=c["lot"].score, expiry_raw=e.expiry_raw, dose_note=e.dose_note,
                stamp=e.stamp, flags=";".join(f.value for f in e.flags),
                needs_review=any(x.needs_review for x in c.values()),
                notes=" | ".join(n for x in c.values() for n in x.notes)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", help="photos (or PDF scans) of one booklet, personal-data page first")
    ap.add_argument("--id", required=True)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--out", default="data/outputs")
    ap.add_argument("--raw", action="store_true", help="also write the model's raw answers to <id>.raw.json "
                    "(test booklets only: it holds everything read)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"{a.id}: {len(a.images)} photo(s) with {a.model}")
    raw: dict | None = {} if a.raw else None
    b = extract(a.images, a.id, a.model, raw)
    if raw is not None:
        (out / f"{a.id}.raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / f"{a.id}.json").write_text(b.model_dump_json(indent=2), encoding="utf-8")
    write_csv(b, out / f"{a.id}.csv")
    p = b.patient
    print(f"  patient: {p.first_name} {p.last_name}, {p.sex.value}, born {p.date_of_birth} "
          f"(age {p.age_years}), {p.city} -> {p.canton}")
    review = sum(any(x.needs_review for x in e.confidence.values()) for e in b.entries)
    print(f"  {len(b.entries)} rows, {review} need review -> {out / (a.id + '.csv')}")


if __name__ == "__main__":
    main()
