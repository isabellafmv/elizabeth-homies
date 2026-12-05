from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES_DIR = ROOT / "engine" / "rules"
GENERATED = ROOT / "data" / "generated"
TODAY = date(2026, 12, 5)  # reference date given in the data pack README
RULES_VERSION = "2026-12-05.wp1-tetanus-safe"  # bump when any rule file changes; logged with every answer

# A booklet entry below this read confidence counts only once the pharmacist
# confirmed it. One threshold for engine, canton layer and web (web/src/lib/constants.ts).
MIN_READ_CONFIDENCE = 0.8
