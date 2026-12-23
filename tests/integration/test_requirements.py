"""The table of requirements names every requirement of the master document, and only tests that exist."""
import re
from cme.db import ROOT
ROWS = [[x.strip() for x in l.strip("|\n").split("|")] for l in (ROOT / "docs/requirements/REQUIREMENTS.md").read_text().splitlines() if l.startswith("| CME-REQ-")]
def test_every_requirement_has_one_row(): assert [r[0] for r in ROWS] == sorted(set(re.findall(r"^\| (CME-REQ-\d{3})", (ROOT / "docs/architecture/MASTER_ARCHITECTURE.md").read_text(), re.M)))
def test_named_tests_exist_and_finished_rows_name_one():
    for i, status, tests, text in ROWS:
        files = re.findall(r"test_\w+\.py", tests); assert status in ("implemented", "in_progress", "planned", "blocked", "verified"), i; assert text, i; assert files or status != "implemented", i
        for f in files: assert any((ROOT / "tests" / d / f).exists() for d in ("integration", "evaluation")), (i, f)
