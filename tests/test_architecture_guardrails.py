"""Architecture guardrail tests preventing drift back to duplicated or boundary-bypassing code."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_web_app_js_does_not_duplicate_python_classifiers():
    app_js = (REPO_ROOT / "deals_tracker" / "web" / "app.js").read_text(encoding="utf-8")
    assert "COMMODITY_TO_DEPT" not in app_js, (
        "app.js must consume exported deal.department instead of duplicating categories.py"
    )
    assert "DEPT_TEXT_RULES" not in app_js, (
        "app.js must consume exported deal.department instead of duplicating categories.py"
    )


def test_sqlite_connect_restricted_to_deals_database_and_cookie_extractor():
    allowed = {
        (REPO_ROOT / "deals_tracker" / "src" / "db" / "connection.py").resolve(),
        (REPO_ROOT / "app_automation" / "src" / "api" / "session_extractor.py").resolve(),
    }
    offenders = []
    for root_dir in ("deals_tracker/src", "stack_engine", "app_automation/src"):
        base = REPO_ROOT / root_dir
        for py_file in base.rglob("*.py"):
            if py_file.resolve() in allowed:
                continue
            text = py_file.read_text(encoding="utf-8", errors="ignore")
            if "sqlite3.connect(" in text:
                offenders.append(str(py_file.relative_to(REPO_ROOT)))
    ops_text = (REPO_ROOT / "ops_queue.py").read_text(encoding="utf-8")
    if "sqlite3.connect(" in ops_text:
        offenders.append("ops_queue.py")
    assert not offenders, f"Unexpected direct sqlite3.connect() outside DealsDatabase: {offenders}"


def test_point_value_constant_single_source_of_truth():
    stores_py = (REPO_ROOT / "deals_tracker" / "src" / "stores.py").resolve()
    offenders = []
    for py_file in (REPO_ROOT / "deals_tracker" / "src").rglob("*.py"):
        if py_file.resolve() == stores_py:
            continue
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        if "0.0274" in text:
            offenders.append(str(py_file.relative_to(REPO_ROOT)))
    assert not offenders, f"Hardcoded point_value 0.0274 found outside stores.py: {offenders}"
