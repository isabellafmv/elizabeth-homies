"""Convert the GSK data-pack PDFs into readable Markdown.

Usage:
    pip install pymupdf4llm
    python scripts/pdf_to_markdown.py            # writes GSK Data/markdown/*.md
    (scripts/update_data.py calls write_one() for each new PDF, into data/staging/markdown)

Each output file gets a short header (source, page count) and a
`<!-- page N -->` marker before every page, so answers can cite pages.
Repeated page headers/footers and page numbers are stripped.

The pharmaSuisse canton overview encodes "allowed / not allowed" only as
green/red cell colours, which text extraction cannot see. That file is
rebuilt by sampling the rendered cell colours instead (see canton_table()).
"""

import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf
import pymupdf4llm

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "GSK Data"
OUT = SRC / "markdown"

PAGE_NOISE = [
    re.compile(r"^\**\d{1,3}\**$"),                       # bare page number
    re.compile(r"^\d{1,3}/\d{1,3}$"),                      # 1/21
    re.compile(r"^Seite \**\d+\** von \**\d+\**$"),        # Seite 2 von 7
    re.compile(r"^zum Inhaltsverzeichnis$"),
]


def is_noise(line, repeated):
    s = line.strip()
    if not s or s.startswith("|"):
        return False
    return s in repeated or any(p.match(s) for p in PAGE_NOISE)


def convert_text_pdf(pdf: Path) -> tuple[str, int]:
    doc = pymupdf.open(pdf)
    pages = pymupdf4llm.to_markdown(doc, page_chunks=True, show_progress=False)
    texts = [p["text"] for p in pages]

    # Lines that recur on many pages are running headers/footers. Headings,
    # list items and table rows are real content even when they repeat (e.g.
    # the KLV doc repeats "Hinweise:" and "Keine Kostenübernahme bei
    # beruflicher Indikation." in every vaccine section), so never strip those.
    counts = Counter()
    for t in texts:
        counts.update({l.strip() for l in t.splitlines() if l.strip()})
    threshold = max(3, int(len(texts) * 0.4))
    repeated = {l for l, n in counts.items()
                if n >= threshold and not l.startswith(("|", "#", "-", "*", ">"))}

    parts = []
    for i, t in enumerate(texts, 1):
        lines = [l.rstrip() for l in t.splitlines() if not is_noise(l, repeated)]
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        parts.append(f"<!-- page {i} -->\n\n{body}")
    return "\n\n".join(parts) + "\n", doc.page_count


VACCINES = ["Covid-19", "Grippe", "FSME", "Hep. A", "Hep. B", "Hep. AB", "MMR", "dTpa",
            "IPV", "HPV", "Meningokokken", "Pneumokokken", "Herpes Zoster", "Varizellen",
            "RSV", "Tollwut¹"]


def canton_table(pdf: Path) -> tuple[str, int]:
    doc = pymupdf.open(pdf)
    page = doc[0]
    words = page.get_text("words")
    kanton = next(w for w in words if w[4] == "Kanton")

    # Column centres from the header row (multi-word headers clustered by x).
    header = sorted((w for w in words if kanton[1] - 12 < w[1] < kanton[3] + 12
                     and w[0] > kanton[2] + 40), key=lambda w: w[0])
    cols = []
    for w in header:
        cx = (w[0] + w[2]) / 2
        if cols and abs(cols[-1][0] - cx) < 25:
            cols[-1][1].append(w[4])
        else:
            cols.append([cx, [w[4]]])
    xs = [c[0] for c in cols if not c[1][0].startswith("[")]
    if len(xs) != len(VACCINES):
        sys.exit(f"pharmaSuisse layout changed: found {len(xs)} vaccine columns")

    cantons = [w for w in words if len(w[4]) == 2 and w[4].isupper()
               and w[0] < kanton[2] + 5 and w[1] > kanton[3]]
    zoom = 4
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))

    def cell(x, y):
        r, g, b = pix.pixel(int(x * zoom), int((y - 3) * zoom))[:3]  # above any '*'
        if g > r + 20:
            v = "✅"
        elif r > g + 30:
            v = "❌"
        else:
            sys.exit(f"unexpected cell colour {(r, g, b)} at {x:.0f},{y:.0f}")
        text = " ".join(w[4] for w in words if abs((w[1] + w[3]) / 2 - y) < 4
                        and abs((w[0] + w[2]) / 2 - x) < 28)
        if text == "*":
            return v + "\\*"
        return f"{v} ({text})" if text else v

    rows = []
    for c in cantons:
        y = (c[1] + c[3]) / 2
        rows.append(f"| **{c[4]}** | 16 | " + " | ".join(cell(x, y) for x in xs) + " |")

    md = f"""<!-- page 1 -->

# Erlaubte Impfungen in der Apotheke nach Kantonen (Stand: 11.11.2026)

**Wichtig:** Es gelten übergeordnet immer die kantonalen Bestimmungen. Bitte wenden Sie sich bei
Unsicherheiten an Ihren Kanton. Sollte eine Information inkorrekt sein, können Sie uns gerne ein Mail
an impfen@pharmasuisse.org senden.

| Kanton | Alter [Jahre] | {" | ".join(VACCINES)} |
|---|---|{"---|" * len(VACCINES)}
{chr(10).join(rows)}

## Legende

- ✅ = erlaubt (im PDF grün) · ❌ = nicht erlaubt (im PDF rot)
- \\* = Nur Folgeimpfungen erlaubt
- ¹ = Nur die präexpositionelle Impfung ist erlaubt (Tollwut).
- FSME = Frühsommer-Meningoenzephalitis · Hep = Hepatitis · MMR = Masern, Mumps und Röteln
- dTpa = Diphtherie, Tetanus, Pertussis (ohne Poliomyelitis) / Diphtherie, Starrkrampf, Keuchhusten (ohne Polio)
- dTpa-IPV = Diphtherie, Tetanus, Pertussis und Poliomyelitis / Diphtherie, Starrkrampf, Keuchhusten und Polio
- HPV = humane Papillomaviren · RSV = Respiratorisches Synzytial-Virus
"""
    return md, doc.page_count


def header(rel: str, pages: int, note: str = "") -> str:
    extra = f"\n> {note}\n>" if note else ""
    return f"""> **Source:** [`{rel}`](../{rel.replace(' ', '%20')}) · {pages} page(s)
>{extra}
> Auto-converted from the PDF by `scripts/pdf_to_markdown.py` for easier reading and search.
> `<!-- page N -->` markers give the original page for citations. Figures and colour coding
> are not carried over. **If anything here disagrees with the PDF, the PDF wins.**

"""


def write_one(pdf: Path, out_dir: Path, rel: str | None = None, name: str | None = None) -> Path:
    """Convert one PDF to out_dir/<name or pdf stem>.md. rel: the path under 'GSK Data/'
    the header links to (default: the PDF's own path there)."""
    if pdf.name.startswith("pharmaSuisse_"):
        md, n = canton_table(pdf)
        note = ("The ✅/❌ cells were read from the PDF's green/red cell colours, "
                "not from text; spot-check against the PDF before relying on a cell.")
    else:
        md, n = convert_text_pdf(pdf)
        note = ""
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{Path(name or pdf.name).stem}.md"
    target.write_text(header(rel or pdf.relative_to(SRC).as_posix(), n, note) + md)
    print(f"{n:3d} pages -> {target}")
    return target


def main():
    for pdf in sorted(SRC.rglob("*.pdf")):
        write_one(pdf, OUT)


if __name__ == "__main__":
    main()
