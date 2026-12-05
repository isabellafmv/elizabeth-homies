"""scripts/update_data.py: staged build, impact report, review gate, promote, rollback.
Runs on a tiny fixture pack in tmp_path (fake PDFs: pages separated by form feeds,
read without poppler), never on data/generated, never on the network."""
import hashlib
import json
from pathlib import Path

import openpyxl
import pytest

from assistant.search import build_index
from assistant.update_check import RULE_FILES, cited_passages
from scripts import update_data as ud
from scripts.fetch_sources import check as fetch_check

META_HEAD = ["ID", "Folder", "File name", "Title", "Publisher / author", "Date / version",
             "Source URL", "Public"]
RULES_HEAD = ["Key", "Canton", "Canton name", "Vaccine", "Pharmacist may vaccinate", "Min. age",
              "Prescription needed", "Vaccine-specific note", "pharmaSuisse 11.11.2026", "Status",
              "Source", "Source URL", "Source date"]
CANTONS_HEAD = ["Canton", "Canton name", "General conditions", "Source", "Source URL", "Source date",
                "Second check", "Status"]


def fake_extract(path):
    return [{"page": i, "text": t} for i, t in enumerate(Path(path).read_text().split("\f"), 1)]


def write_metadata(pack, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sources"
    ws.append(META_HEAD)
    for r in rows:
        ws.append(r)
    wb.save(pack / "04_Sources_metadata.xlsx")


def write_table(path, flu=("Allowed", 16), hz=("Allowed", 16)):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Rules"
    ws.append(RULES_HEAD)
    for vaccine, (perm, age) in (("Influenza", flu), ("RSV", hz)):
        ws.append([f"ZZ|{vaccine}", "ZZ", "Testkanton", vaccine, perm, age, "No", None, "Allowed",
                   "Confirmed", "Test law", "https://example.org/zz", "01.01.2027"])
    c = wb.create_sheet("Cantons")
    c.append(CANTONS_HEAD)
    c.append(["ZZ", "Testkanton", "Healthy adults", "Test law", "https://example.org/zz", "01.01.2027",
              "Checked", "Confirmed"])
    n = wb.create_sheet("National_2027")
    n.append(["Topic", "Rule from 01.01.2027", "Source"])
    n.append(["Scope", "Art. 12a", "D91"])
    wb.save(path)


META_ROWS = [
    ["D91", "01_Official_documents", "d91.pdf", "Test plan", "BAG", "v1", "https://example.org/d91.pdf", None],
    ["T01", "(root)", "02_Cantonal_table.xlsx", "Table", "GSK", "Freeze 02.12.2026", "n/a", None],
]


@pytest.fixture
def repo(tmp_path):
    """A tmp 'repo' with a pack and live data built from it."""
    paths = ud.Paths(root=tmp_path, generated=tmp_path / "data" / "generated",
                     staging=tmp_path / "data" / "staging", previous=tmp_path / "data" / "previous",
                     rolled_back=tmp_path / "data" / "rolled_back", pack=tmp_path / "data" / "raw" / "pack")
    docs = paths.pack / "01_Official_documents"
    docs.mkdir(parents=True)
    (docs / "d91.pdf").write_text("Page one text.\fImpfungen in der Apotheke ab 16 Jahren.")
    write_metadata(paths.pack, META_ROWS)
    write_table(paths.pack / "02_Cantonal_table.xlsx")
    ud.extract_sources.build(paths.pack, paths.generated, extract=fake_extract, log=lambda *_: None)
    ud.build_cantons.build(paths.pack / "02_Cantonal_table.xlsx", paths.generated, log=lambda *_: None)
    return paths


def stage(paths, **kw):
    return ud.stage(paths, extract=fake_extract, golden=False, fixtures=False, markdown=False,
                    log=lambda *_: None, **kw)


def tree_hash(folder):
    h = hashlib.sha256()
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            h.update(str(f.relative_to(folder)).encode() + f.read_bytes())
    return h.hexdigest()


def new_pdf(tmp_path, text="Page one text.\fImpfungen in der Apotheke ab 18 Jahren."):
    p = tmp_path / "incoming" / "d91_v2.pdf"
    p.parent.mkdir(exist_ok=True)
    p.write_text(text)
    return p


def sign_all(paths, initials="IMV"):
    items = json.loads((paths.staging / "BUILD.json").read_text())["items"]
    (paths.staging / "REVIEWED.txt").write_text("".join(f"{i['key']}  {initials}\n" for i in items))


# --- 1. staged build -----------------------------------------------------------------

def test_staging_never_touches_generated(repo, tmp_path):
    before = tree_hash(repo.generated)
    stage(repo, pdfs={"D91": new_pdf(tmp_path)}, versions={"D91": "v2"},
          table=_table(tmp_path, flu=("Not in cantonal list", 16)))
    assert tree_hash(repo.generated) == before
    staged = json.loads((repo.staging / "sources.json").read_text())
    assert "ab 18 Jahren" in staged["D91"]["pages"][1]["text"]
    assert staged["D91"]["version"] == "v2"
    for name in ("cantons.json", "VERSION.json", "BUILD.json", "REPORT.md"):
        assert (repo.staging / name).exists(), name


def test_changed_text_with_same_version_is_refused(repo, tmp_path):
    with pytest.raises(ud.BuildError, match="version is still 'v1'"):
        stage(repo, pdfs={"D91": new_pdf(tmp_path)})


def test_same_text_new_file_is_nothing_affected(repo, tmp_path):
    same = new_pdf(tmp_path, (repo.pack / "01_Official_documents" / "d91.pdf").read_text())
    assert stage(repo, pdfs={"D91": same}) == 0
    assert "Nothing affected" in (repo.staging / "REPORT.md").read_text()


def test_unknown_doc_id_needs_a_metadata_row(repo, tmp_path):
    with pytest.raises(ud.BuildError, match="add a row"):
        stage(repo, pdfs={"D99": new_pdf(tmp_path)}, versions={})


def test_new_public_document_lands_in_the_search_index(repo):
    (repo.pack / "01_Official_documents" / "d96.pdf").write_text("Neue Empfehlung Gürtelrose ab 50 Jahren.")
    (repo.pack / "01_Official_documents" / "x01.pdf").write_text("Internes Gürtelrose Memo.")
    write_metadata(repo.pack, META_ROWS + [
        ["D96", "01_Official_documents", "d96.pdf", "New bulletin", "BAG", "v1", "https://example.org/d96.pdf", "yes"],
        ["X01", "01_Official_documents", "x01.pdf", "Internal memo", "GSK", "v1", "n/a", "no"],
    ])
    assert stage(repo) == 1
    docs = json.loads((repo.staging / "sources.json").read_text())
    assert docs["D96"]["public"] and not docs["X01"]["public"]
    indexed = {p.doc_id for p in build_index(docs).pages}
    assert "D96" in indexed and "D91" in indexed
    assert "X01" not in indexed and "T01" not in indexed
    assert [h.doc_id for h in build_index(docs).search("Gürtelrose")] == ["D96"]
    build = json.loads((repo.staging / "BUILD.json").read_text())
    assert {"doc:D96", "doc:X01"} <= {i["key"] for i in build["items"]}


def test_public_column_must_be_yes_or_no(repo):
    write_metadata(repo.pack, [[*META_ROWS[0][:-1], "maybe"], META_ROWS[1]])
    with pytest.raises(ud.BuildError, match="yes or no"):
        stage(repo)


# --- 2. impact report ------------------------------------------------------------------

def _table(tmp_path, **kw):
    p = tmp_path / "incoming" / "02_Cantonal_table.xlsx"
    p.parent.mkdir(exist_ok=True)
    write_table(p, **kw)
    return p


def test_canton_diff_finds_changed_permission_and_min_age(repo, tmp_path):
    code = stage(repo, table=_table(tmp_path, flu=("Not in cantonal list", 16), hz=("Allowed", 65)))
    assert code == 1
    items = {i["key"]: i for i in json.loads((repo.staging / "BUILD.json").read_text())["items"]}
    flu, rsv = items["ZZ|Influenza"], items["ZZ|RSV"]
    assert 'permission: "allowed" → "not_in_list"' in flu["details"]
    assert "canton.permission" in flu["rules"]
    assert "min_age: 16 → 65" in rsv["details"] and rsv["rules"] == ["canton.min_age"]
    report = (repo.staging / "REPORT.md").read_text()
    assert "ZZ|Influenza" in report and "Sign-off" in report


def test_canton_diff_names_the_status_flag():
    flags = {"status_flags": [{"id": "canton.conf.pharmasuisse_only", "match": "pharmaSuisse only"}]}
    old = {"rules": {"AI|RSV": {"status": "Confirmed"}}}
    new = {"rules": {"AI|RSV": {"status": "pharmaSuisse only"}}}
    (item,) = ud.canton_diff(old, new, flags)
    assert "canton.conf.pharmasuisse_only" in item.rules


def test_golden_diff_marks_expected_fields():
    before = {"c1": {"next_questions": [], "influenza": {"status": "due", "may_vaccinate_here": True}}}
    after = {"c1": {"next_questions": [], "influenza": {"status": "due", "may_vaccinate_here": False}}}
    (item,) = ud.golden_diff(before, after, {"c1": {"influenza.may_vaccinate_here"}})
    assert item.rules == ["influenza.may_vaccinate_here"]
    assert not ud.needs_signoff(item)  # evidence; tests/test_golden.py gates it


def test_pdf_finding_counts_as_reviewed_once_its_citation_changed():
    p = cited_passages(RULE_FILES)[0]
    item = {"kind": "pdf", "key": f"{p.file}:{p.cite_id}", "rules": ["some.rule"], "title": "",
            "cite": {"file": p.file, "cite_id": p.cite_id, "doc_id": p.doc_id, "page": p.page, "quote": p.quote}}
    assert ud.unreviewed([item], {}) == [item]                      # citation as at build time
    assert ud.unreviewed([item], {"some.rule": "IMV"}) == []         # rule signed off
    stale = {**item, "cite": {**item["cite"], "quote": "the old wording"}}
    assert ud.unreviewed([stale], {}) == []                         # quote was updated since


# --- 3. gate, promote, rollback ----------------------------------------------------------

def _changed(repo, tmp_path):
    return stage(repo, pdfs={"D91": new_pdf(tmp_path)}, versions={"D91": "v2"},
                 table=_table(tmp_path, flu=("Not in cantonal list", 16)))


def test_promote_refuses_unreviewed_findings(repo, tmp_path):
    assert _changed(repo, tmp_path) == 1
    before = tree_hash(repo.generated)
    run = lambda _s: True  # noqa: E731
    assert ud.promote(repo, run_tests=run, fixtures=False, log=lambda *_: None) == 1
    (repo.staging / "REVIEWED.txt").write_text("ZZ|Influenza\n")           # no initials
    assert ud.promote(repo, run_tests=run, fixtures=False, log=lambda *_: None) == 1
    (repo.staging / "REVIEWED.txt").write_text("ZZ|Influenza  XX\n")       # the template's placeholder
    assert ud.promote(repo, run_tests=run, fixtures=False, log=lambda *_: None) == 1
    assert tree_hash(repo.generated) == before and not repo.previous.exists()


def test_promote_refuses_when_tests_fail(repo, tmp_path):
    _changed(repo, tmp_path)
    sign_all(repo)
    before = tree_hash(repo.generated)
    assert ud.promote(repo, run_tests=lambda _s: False, fixtures=False, log=lambda *_: None) == 1
    assert tree_hash(repo.generated) == before and repo.staging.exists()


def test_promote_refuses_edited_staging_and_demo_builds(repo, tmp_path):
    _changed(repo, tmp_path)
    sign_all(repo)
    build = json.loads((repo.staging / "BUILD.json").read_text())
    (repo.staging / "BUILD.json").write_text(json.dumps({**build, "demo": True}))
    assert ud.promote(repo, run_tests=lambda _s: True, fixtures=False, log=lambda *_: None) == 1
    (repo.staging / "BUILD.json").write_text(json.dumps(build))
    (repo.staging / "cantons.json").write_text("{}")
    assert ud.promote(repo, run_tests=lambda _s: True, fixtures=False, log=lambda *_: None) == 1
    assert not repo.previous.exists()


def test_promote_then_rollback(repo, tmp_path):
    (repo.generated / ".gitkeep").write_text("")
    (repo.generated / "REVIEWED.txt").write_text("ZZ|Influenza  OLD\n")   # from an earlier update
    old_sources = (repo.generated / "sources.json").read_text()
    old_pdf = (repo.pack / "01_Official_documents" / "d91.pdf").read_text()
    _changed(repo, tmp_path)
    sign_all(repo)
    assert ud.promote(repo, run_tests=lambda _s: True, fixtures=False, log=lambda *_: None) == 0
    live = json.loads((repo.generated / "sources.json").read_text())
    assert live["D91"]["version"] == "v2"
    version = json.loads((repo.generated / "VERSION.json").read_text())
    assert version["docs"]["D91"]["version"] == "v2" and version["promoted_at"]
    assert version["data_version"].endswith(ud.content_hash(repo.generated))
    assert "ab 18" in (repo.pack / "01_Official_documents" / "d91.pdf").read_text()      # installed
    assert (repo.root / "GSK Data" / "Official Docs" / "d91.pdf").exists()
    meta = ud.extract_sources.metadata(repo.pack)
    assert next(m for m in meta if m["ID"] == "D91")["Date / version"] == "v2"            # kept for make data
    assert not repo.staging.exists() and (repo.previous / "sources.json").read_text() == old_sources
    assert (repo.generated / ".gitkeep").exists()
    assert "OLD" not in (repo.generated / "REVIEWED.txt").read_text()     # never carried over

    assert ud.rollback(repo, log=lambda *_: None) == 0
    assert (repo.generated / "sources.json").read_text() == old_sources
    assert (repo.pack / "01_Official_documents" / "d91.pdf").read_text() == old_pdf
    assert not (repo.root / "GSK Data" / "Official Docs" / "d91.pdf").exists()
    assert not repo.previous.exists() and (repo.rolled_back / "VERSION.json").exists()


# --- 5. fetch ---------------------------------------------------------------------------------

def test_fetch_reports_changed_pdfs_and_never_fetches_the_table(repo, tmp_path):
    write_metadata(repo.pack, META_ROWS + [
        ["D92", "01_Official_documents", "d92.pdf", "Bulletin", "BAG", "v1", "https://example.org/d92", None]])
    (repo.pack / "01_Official_documents" / "d92.pdf").write_text("x")
    asked = []

    def fake_get(url):
        asked.append(url)
        return b"%PDF-1.7 new" if url.endswith("d91.pdf") else b"<html>bulletin</html>"

    res = {r["doc_id"]: r for r in fetch_check(repo.pack, tmp_path / "dl", fetch=fake_get, log=lambda *_: None)}
    assert res["D91"]["status"] == "CHANGED" and res["D91"]["path"].read_bytes() == b"%PDF-1.7 new"
    assert res["D92"]["status"].startswith("not a PDF")
    assert "T01" not in res and all("example.org" in u for u in asked)
