"""Agent guides: CLAUDE.md and AGENTS.md are the same file for different tools."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_claude_md_and_agents_md_are_identical():
    assert (ROOT / "CLAUDE.md").read_text() == (ROOT / "AGENTS.md").read_text(), \
        "CLAUDE.md and AGENTS.md differ: edit one, then copy it over the other"
