"""Every template the engine can emit must exist in all four languages (de, fr, en, it)."""
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "web" / "src" / "i18n"


def _reasons(node) -> set[str]:
    if isinstance(node, dict):
        found = {v for k, v in node.items() if (k == "reason" or k.endswith("_reason")) and isinstance(v, str)}
        return found.union(*(_reasons(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_reasons(v) for v in node))
    return set()


def emitted_templates() -> set[str]:
    found = set()
    for f in [*(ROOT / "engine" / "rules").glob("*.yaml"), *(ROOT / "cantons").glob("*.yaml")]:
        found |= _reasons(yaml.safe_load(f.read_text()))
    for f in [*(ROOT / "engine").glob("*.py"), ROOT / "cantons" / "lookup.py", ROOT / "api" / "service.py"]:
        src = f.read_text()
        found |= set(re.findall(r'template="(\w+)"', src)) | set(re.findall(r'_t\("(\w+)"', src))
        found |= set(re.findall(r'"(calc_\w+)"', src))
    return found


def test_all_languages_cover_all_templates():
    for lang in ("de", "fr", "en", "it"):
        keys = set(json.loads((I18N / f"{lang}.json").read_text()))
        missing = emitted_templates() - keys
        assert not missing, f"{lang}.json is missing {sorted(missing)}"


def test_de_and_fr_have_the_same_keys():
    de = set(json.loads((I18N / "de.json").read_text()))
    fr = set(json.loads((I18N / "fr.json").read_text()))
    assert de == fr, f"only in de: {sorted(de - fr)}, only in fr: {sorted(fr - de)}"
