# Synthetic vaccination booklet dataset

20 fictional open-booklet images paired by basename with 20 JSON records. Images are AI-generated photographs, not scans of real health records. Personal identities, clinicians, clinics, signatures and lot identifiers are fictional. Lot identifiers are placeholders, not verified manufacturer batches; the same placeholder can appear for different products. Product names correspond to real vaccines.

## Labels

Each JSON contains person_name, date_of_birth and entries with vaccine, brand, lot_number, date, dose and legibility. Dates are normalized to ISO 8601. Printed trademark symbols are not part of the brand label. Numbered doses use strings "1", "2", "3"; booster and annual are recorded literally. Corrected dates use the final uncrossed date. Entries are chronological; equal-date entries retain their image ordering. Each image shows an excerpt rather than a complete lifetime vaccination history; earlier primary series may be outside the excerpt when a booster is listed.

Legibility is an image-level annotation of each entry, with clear/hard values; hard includes faded text, corrections and messy handwriting. Six of the 20 booklets contain hard entries (03, 06, 09, 12, 15, 18). Difficulty labels are subjective rather than measured OCR error rates.

All vaccination dates are after the corresponding date of birth and on or before 2026-12-05. There are 113 entries, with 2–15 per booklet. Identity DOBs are intentionally displayed in ISO format; vaccination dates mix numeric European and written-month formats.

## Schedule references used in construction

- https://www.cdc.gov/vaccines/hcp/imz-schedules/child-adolescent-notes.html
- https://www.cdc.gov/vaccines/hcp/imz-schedules/child-adolescent-catch-up.html
- https://www.medicines.org.uk/emc/product/2586/smpc (Infanrix hexa)
- https://www.ema.europa.eu/en/medicines/human/EPAR/twinrix-adult
- https://www.medicines.org.uk/emc/product/100651/pil (Rabipur)
- https://www.rki.de/SharedDocs/FAQs/DE/Impfen/FSME-Impfung/FSME-Impfung.html

The histories illustrate plausible timing and age/product combinations, not a single country's complete recommended schedule. No clinical-use inference should be drawn from these fictional excerpts.

prompts.json preserves the generation specifications. manifest.json combines all 20 annotations. Individual PNG and JSON basenames identify pairs. The source images were generated with the built-in image generator and reviewed against their intended records.
