"""Architecture guardrail tests preventing drift back to duplicated or boundary-bypassing code."""

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _iter_non_docstring_string_literals(py_file: Path):
    """Yield (lineno, value) for non-docstring string constants in a Python file."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    docstring_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                if isinstance(node.body[0].value.value, str):
                    docstring_nodes.add(node.body[0].value)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in docstring_nodes:
            yield node.lineno, node.value


def _iter_web_source_files():
    web_root = REPO_ROOT / "deals_tracker" / "web"
    for ext in ("*.ts", "*.js"):
        for src_file in web_root.rglob(ext):
            rel = str(src_file.relative_to(REPO_ROOT)).replace("\\", "/")
            if "/node_modules/" in rel or "/dist/" in rel or rel.endswith(".test.ts"):
                continue
            yield src_file


def test_web_app_js_does_not_duplicate_python_classifiers():
    for src_file in _iter_web_source_files():
        content = src_file.read_text(encoding="utf-8")
        rel = src_file.relative_to(REPO_ROOT)
        assert "COMMODITY_TO_DEPT" not in content, (
            f"{rel} must consume exported deal.department instead of duplicating categories.py"
        )
        assert "DEPT_TEXT_RULES" not in content, (
            f"{rel} must consume exported deal.department instead of duplicating categories.py"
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
    from deals_tracker.src.stores import STORE_LOYALTY_CONFIGS

    stores_py = (REPO_ROOT / "deals_tracker" / "src" / "stores.py").resolve()
    canonical_values = set()
    for cfg in STORE_LOYALTY_CONFIGS.values():
        val = cfg["point_value"]
        # Match both "0.015" and "0.0150" style float literals
        canonical_values.add(str(val))
        canonical_values.add(f"{val:.4f}")

    offenders = []
    for root_dir in ("deals_tracker/src", "stack_engine", "app_automation/src"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if py_file.resolve() == stores_py:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    if str(node.value) in canonical_values or f"{node.value:.4f}" in canonical_values:
                        offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} ({node.value})")
    assert not offenders, (
        f"Hardcoded loyalty point_value literal found outside stores.py: {offenders}"
    )


def test_tomthumb_package_single_source_of_truth():
    canonical = (REPO_ROOT / "app_automation" / "src" / "utils" / "wsa_utils.py").resolve()
    offenders = []
    for root_dir in ("app_automation/src", "deals_tracker/src", "stack_engine"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if py_file.resolve() == canonical:
                continue
            for lineno, value in _iter_non_docstring_string_literals(py_file):
                if "com.safeway.client.android.tomthumb" in value:
                    offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{lineno}")
    assert not offenders, (
        f"Hardcoded Tom Thumb package literal found outside wsa_utils.py: {offenders}"
    )


def test_rules_reuses_canonical_per_lb_regex():
    rules_py = (REPO_ROOT / "deals_tracker" / "src" / "normalizer" / "rules.py").read_text(encoding="utf-8")
    assert "_PER_LB_PRICE_RE" not in rules_py, (
        "rules.py must reuse PER_LB_PRICE_RE from units.py instead of re-declaring _PER_LB_PRICE_RE"
    )
    assert "PER_LB_PRICE_RE" in rules_py


def test_grouping_derives_store_brand_prefix_regex_from_vocabulary():
    grouping_py = (REPO_ROOT / "deals_tracker" / "src" / "grouping.py").read_text(encoding="utf-8")
    assert "Signature SELECT|Signature Farms" not in grouping_py, (
        "grouping.py must derive store brand prefix stripping from vocabulary.FRESH_MEAT_STORE_BRANDS"
    )
    assert "FRESH_MEAT_STORE_BRANDS" in grouping_py


def test_no_raw_coupon_type_literals_outside_matcher():
    canonical = (REPO_ROOT / "stack_engine" / "matcher.py").resolve()
    coupon_types = {"EXPLICIT_FREE", "STORE_COUPON", "DEPT_SAVINGS", "MFG_COUPON"}
    offenders = []
    for root_dir in ("stack_engine", "app_automation/src/coupon_optimizer"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if py_file.resolve() == canonical:
                continue
            for lineno, value in _iter_non_docstring_string_literals(py_file):
                if value in coupon_types:
                    offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{lineno} ({value})")
    assert not offenders, (
        f"Raw CouponType string literal found outside stack_engine/matcher.py; use CouponType enum: {offenders}"
    )


def test_no_new_private_cross_subproject_imports():
    offenders = []
    scan_targets = [
        ("app_automation", ("deals_tracker", "stack_engine")),
        ("stack_engine", ("app_automation", "deals_tracker")),
        ("deals_tracker/src", ("app_automation", "stack_engine")),
    ]
    for root_dir, foreign_pkgs in scan_targets:
        base = REPO_ROOT / root_dir
        for py_file in base.rglob("*.py"):
            rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
            if "/scratch/" in rel or "/test/" in rel or "/tests/" in rel:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    top_pkg = node.module.split(".")[0]
                    if top_pkg not in foreign_pkgs:
                        continue
                    for alias in node.names:
                        if alias.name.startswith("_"):
                            offenders.append(f"{rel}:{node.lineno} imports {node.module}.{alias.name}")
    assert not offenders, f"Private cross-subproject imports detected: {offenders}"


def test_formatters_js_does_not_regex_parse_backend_prose():
    content = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "formatters.ts").read_text(encoding="utf-8")
    forbidden_patterns = (
        "new all-time low",
        "matches all-time low",
        "POINT\\s+FREEBIE",
        "CHOICE\\s+POINTS",
    )
    found = [p for p in forbidden_patterns if p in content]
    assert not found, (
        f"formatters.ts must consume structured export fields instead of regex-parsing prose: {found}"
    )


def test_web_js_does_not_regex_match_badge_keys():
    import re

    forbidden_regexes = (
        "/ATL|ALL[-_]TIME/i",
        "/HIKE/i",
        "/POINTS_FREEBIE/i",
        "/POINTS_REWARD|REWARD/i",
        "/POINTS_REDEMPTION/i",
        "/SPEND_SAVE|SPEND/i",
        "/PERCENT_OFF|DISCOUNT/i",
        "/CYCLE|REFRESH/i",
        "/FIRST_SEEN|FIRST/i",
    )
    badge_regex_re = re.compile(r"/[^/\n]+/[gimsuy]*\.test\([^)\n]*\.badge\b|\bbadgeKey\([^)\n]*\)\.match\(")
    offenders = []
    for src_file in _iter_web_source_files():
        content = src_file.read_text(encoding="utf-8")
        rel = src_file.relative_to(REPO_ROOT)
        for pat in forbidden_regexes:
            if pat in content:
                offenders.append(f"{rel}: {pat}")
        for m in badge_regex_re.finditer(content):
            offenders.append(f"{rel}: inline badge regex `{m.group(0)}`")
    assert not offenders, (
        f"Web TS/JS must consume badge_registry metadata / formatters.ts predicates instead of regex-matching badge keys: {offenders}"
    )


def test_rules_reuses_canonical_per_lb_and_protein_sets():
    rules_py = (REPO_ROOT / "deals_tracker" / "src" / "normalizer" / "rules.py").read_text(encoding="utf-8")
    assert "_PER_LB_FALLBACK_RE" not in rules_py, (
        "rules.py must reuse PER_LB_PRICE_RE from units.py instead of defining _PER_LB_FALLBACK_RE"
    )
    assert "_FRESH_PROTEIN_TERMS" not in rules_py, (
        "rules.py must reuse FRESH_PROTEIN_TERMS from vocabulary.py instead of re-declaring _FRESH_PROTEIN_TERMS"
    )
    assert "FRESH_PROTEIN_TERMS" in rules_py


def test_deals_tracker_does_not_import_app_automation():
    offenders = []
    for py_file in (REPO_ROOT / "deals_tracker" / "src").rglob("*.py"):
        rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] == "app_automation":
                    offenders.append(f"{rel}:{node.lineno} imports {node.module}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == "app_automation":
                        offenders.append(f"{rel}:{node.lineno} imports {alias.name}")
    assert not offenders, (
        f"deals_tracker/src must not import app_automation directly (use register_app_bridge): {offenders}"
    )


def test_no_internal_circular_lazy_imports_in_app_automation():
    hierarchy_py = (REPO_ROOT / "app_automation" / "src" / "utils" / "hierarchy_utils.py").read_text(encoding="utf-8")
    assert "gesture import _app_bounds" not in hierarchy_py, (
        "hierarchy_utils.py must own get_app_bounds instead of importing _app_bounds from gesture.py"
    )
    app_states_py = (REPO_ROOT / "app_automation" / "src" / "state" / "app_states.py").read_text(encoding="utf-8")
    assert "navigator import handle_state" not in app_states_py, (
        "app_states.py must not import navigator.handle_state"
    )
    assert "register_default_state_handler" not in app_states_py, (
        "app_states.py must use explicit fallback_handler injection instead of global state registration"
    )
    assert "_DEFAULT_STATE_HANDLER" not in app_states_py, (
        "app_states.py must not keep module-level _DEFAULT_STATE_HANDLER global state"
    )


def test_large_file_line_count_ratchet():
    # Headroom policy:
    # - Set caps at ~15-20% headroom (floor: +50 lines) above the post-refactor baseline for active
    #   modules so routine related patches do NOT trigger churn or tempt agents to compress code
    #   into dense one-liners / bump caps blindly.
    # - Only lower a cap after a real structural drop (e.g., splitting a module or converting
    #   procedural handlers into a declarative table), keeping generous headroom above the new size.
    # - Complexity growth inside that headroom is guarded by test_mccabe_complexity_budget below.
    caps = {
        "deals_tracker/web/src/main.ts": 400,
        "deals_tracker/web/src/state/app_state.ts": 300,
        "deals_tracker/web/src/views/feed_controller.ts": 550,
        "deals_tracker/web/src/views/categorize_controller.ts": 330,
        "deals_tracker/web/src/views/drawer_controller.ts": 220,
        "deals_tracker/web/src/lib/deals_api.ts": 200,
        "deals_tracker/web/src/lib/renderer.ts": 690,
        "deals_tracker/web/src/lib/scoring.ts": 420,
        "deals_tracker/web/src/lib/badges.ts": 200,
        "deals_tracker/web/src/lib/grouping.ts": 235,
        "deals_tracker/src/analyzer.py": 680,
        "deals_tracker/src/promo_extractor.py": 670,
        "deals_tracker/src/giant_grid_fetcher.py": 830,
        "deals_tracker/src/db/analytics.py": 710,
        "deals_tracker/src/db/flyers.py": 730,
        "deals_tracker/src/sync_pipeline.py": 740,
        "deals_tracker/src/fetcher.py": 590,
        "deals_tracker/src/normalizer/normalizer.py": 660,
        "deals_tracker/src/normalizer/expander.py": 660,
        "deals_tracker/src/normalizer/rules.py": 560,
        "deals_tracker/src/normalizer/meat_rules.py": 260,
        "deals_tracker/src/formatter.py": 755,
        "deals_tracker/src/grouping.py": 765,
        "deals_tracker/src/cli.py": 720,
        "app_automation/src/state/app_states.py": 630,
        "app_automation/src/orchestration/navigation_actions.py": 770,
        "app_automation/src/coupon_optimizer/catalog_searcher.py": 740,
        "app_automation/src/bridge/circular_bridge.py": 560,
        "app_automation/src/workflows/checkin_workflow.py": 700,
        "app_automation/src/workflows/auth_workflow.py": 720,
        "app_automation/src/workflows/challenges_workflow.py": 670,
        "app_automation/src/workflows/dialog_handlers.py": 660,
        "app_automation/src/workflows/health_registration_workflow.py": 630,
        "app_automation/src/workflows/habit_workflow.py": 600,
        "app_automation/src/workflows/goal_manager.py": 580,
        "app_automation/src/utils/wsa_utils.py": 560,
    }
    over = []
    for rel, max_lines in caps.items():
        count = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        if count > max_lines:
            over.append(f"{rel}: {count} lines (cap {max_lines})")
    assert not over, (
        f"Large file grew past ratchet cap; extract a focused module instead of patching in place: {over}"
    )


def test_no_private_get_connection_outside_db_package():
    db_dir = (REPO_ROOT / "deals_tracker" / "src" / "db").resolve()
    offenders = []
    for target in ("deals_tracker/src", "stack_engine", "app_automation/src"):
        for py_file in (REPO_ROOT / target).rglob("*.py"):
            if db_dir in py_file.resolve().parents:
                continue
            text = py_file.read_text(encoding="utf-8", errors="ignore")
            if "._get_connection(" in text:
                offenders.append(str(py_file.relative_to(REPO_ROOT)))
    if "._get_connection(" in (REPO_ROOT / "ops_queue.py").read_text(encoding="utf-8"):
        offenders.append("ops_queue.py")
    assert not offenders, f"Private _get_connection() bypass found outside deals_tracker/src/db/: {offenders}"


def test_adb_helpers_single_source_of_truth():
    canonical = (REPO_ROOT / "app_automation" / "src" / "utils" / "device_session.py").resolve()
    offenders = []
    for py_file in (REPO_ROOT / "app_automation" / "src").rglob("*.py"):
        if py_file.resolve() == canonical:
            continue
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        if "def get_adb_path(" in text or "DEFAULT_DEVICE_ADDRESS =" in text:
            offenders.append(str(py_file.relative_to(REPO_ROOT)))
    assert not offenders, f"ADB/device helper duplicated outside device_session.py: {offenders}"


def test_analytics_reuses_canonical_cleaner_and_vocabulary():
    analytics_py = (REPO_ROOT / "deals_tracker" / "src" / "db" / "analytics.py").read_text(encoding="utf-8")
    assert "Signature SELECT|Signature Farms" not in analytics_py, (
        "db/analytics.py must derive store brand prefix regex from vocabulary.FRESH_MEAT_STORE_BRANDS"
    )
    assert "CONTAINER_AFTER_UNIT" in analytics_py, (
        "db/analytics.py must reuse CONTAINER_AFTER_UNIT from normalizer.cleaner"
    )


def test_grouping_js_consumes_exported_group_fields():
    from deals_tracker.src.grouping import _GROUP_TITLE_OVERRIDES
    from deals_tracker.src.normalizer.vocabulary import FRESH_MEAT_STORE_BRANDS

    grouping_ts = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "grouping.ts").read_text(encoding="utf-8")
    override_brands = sorted({b for brands, _title in _GROUP_TITLE_OVERRIDES for b in brands})
    forbidden_brands = override_brands + sorted(FRESH_MEAT_STORE_BRANDS)
    leaked = [b for b in forbidden_brands if b in grouping_ts]
    assert not leaked, (
        f"grouping.ts must consume exported group_key/group_title instead of duplicating brand overrides: {leaked}"
    )
    assert "deal.group_key" in grouping_ts
    assert "group_title" in grouping_ts


def test_no_global_mutable_app_bridge_registration():
    sync_py = (REPO_ROOT / "deals_tracker" / "src" / "sync_pipeline.py").read_text(encoding="utf-8")
    assert "_REGISTERED_APP_BRIDGE" not in sync_py, (
        "sync_pipeline.py must use explicit bridge injection instead of global mutable state"
    )
    assert "register_app_bridge" not in sync_py, (
        "sync_pipeline.py must not expose register_app_bridge(); pass bridge= explicitly"
    )


def test_web_js_uses_badge_registry_metadata_not_hardcoded_sets():
    badges_ts = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "badges.ts").read_text(encoding="utf-8")
    assert "EXTENDED_BADGE_KEYS" not in badges_ts, (
        "badges.ts must read meta.is_extended from exported badge_registry instead of hardcoding EXTENDED_BADGE_KEYS"
    )
    assert "* 1.15" not in badges_ts, (
        "badges.ts must consume exported is_price_above_avg instead of hardcoding a 1.15 threshold"
    )
    scoring_ts = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "scoring.ts").read_text(encoding="utf-8")
    assert "POINTS_BADGE_KEYS" not in scoring_ts, (
        "scoring.ts must read meta.is_points from exported badge_registry instead of hardcoding POINTS_BADGE_KEYS"
    )


def test_proprietary_promo_overrides_ratchet():
    from deals_tracker.src.grouping import _GROUP_TITLE_OVERRIDES
    from deals_tracker.src.normalizer.banner_rules import _SPECIAL_BUNDLE_RULES
    from deals_tracker.src.normalizer.rules import (
        DEFAULT_PACK_SIZE_RULES,
        _PROPRIETARY_PROMO_OVERRIDES,
    )

    assert len(_PROPRIETARY_PROMO_OVERRIDES) <= 1, (
        "Avoid accumulating one-off entries in _PROPRIETARY_PROMO_OVERRIDES; fix the general parser or vocabulary tables instead"
    )
    assert len(_SPECIAL_BUNDLE_RULES) <= 1, (
        "Avoid accumulating one-off entries in _SPECIAL_BUNDLE_RULES; prefer general promo parsing"
    )
    assert len(_GROUP_TITLE_OVERRIDES) <= 3, (
        "Avoid accumulating one-off entries in _GROUP_TITLE_OVERRIDES; derive titles from canonical brand/category metadata"
    )
    assert len(DEFAULT_PACK_SIZE_RULES) <= 2, (
        "Avoid accumulating one-off entries in DEFAULT_PACK_SIZE_RULES; prefer general unit parsing or app enrichment"
    )


def test_web_grouping_and_scoring_consume_backend_flags_not_prose_regexes():
    grouping_ts = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "grouping.ts").read_text(encoding="utf-8")
    assert "buy this\\s+" not in grouping_ts, (
        "grouping.ts must consume backend-computed is_meal_deal / is_meal_deal_anchor instead of regex-parsing raw_title"
    )
    assert "meal_deal_anchor" in grouping_ts or "is_meal_deal" in grouping_ts
    scoring_ts = (REPO_ROOT / "deals_tracker" / "web" / "src" / "lib" / "scoring.ts").read_text(encoding="utf-8")
    assert "/bogo|buy/i" not in scoring_ts, (
        "scoring.ts must consume exported is_promo_offer instead of regex-matching promo_detail"
    )
    assert "/choice|points/i" not in scoring_ts, (
        "scoring.ts must consume exported is_points_offer instead of regex-matching promo_detail"
    )


def _find_ruff_binary() -> str:
    import shutil
    import sys

    venv_ruff_win = Path(sys.executable).parent / "ruff.exe"
    if venv_ruff_win.exists():
        return str(venv_ruff_win)
    venv_ruff = Path(sys.executable).parent / "ruff"
    if venv_ruff.exists():
        return str(venv_ruff)
    repo_venv_ruff = REPO_ROOT / "app_automation" / ".venv" / "Scripts" / "ruff.exe"
    if repo_venv_ruff.exists():
        return str(repo_venv_ruff)
    found = shutil.which("ruff")
    if found:
        return found
    raise AssertionError("ruff binary not found for McCabe complexity budget check")


def test_mccabe_complexity_budget():
    """Enforce McCabe complexity <= 18 for all new functions and ratchet-only caps for legacy hotspots."""
    import json
    import re
    import subprocess

    default_max = 18
    # Zero grandfathered complexity exceptions remain: every function across deals_tracker/src,
    # stack_engine, and app_automation/src must stay at McCabe complexity <= 18.
    grandfathered_caps: dict[str, int] = {}

    ruff_bin = _find_ruff_binary()
    proc = subprocess.run(
        [
            ruff_bin,
            "check",
            "--select",
            "C901",
            "--config",
            f"lint.mccabe.max-complexity={default_max}",
            "--output-format",
            "json",
            "deals_tracker/src",
            "stack_engine",
            "app_automation/src",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    items = json.loads(proc.stdout or "[]")
    msg_re = re.compile(r"`([^`]+)` is too complex \((\d+) > \d+\)")
    offenders = []
    for item in items:
        rel = str(Path(item["filename"]).resolve().relative_to(REPO_ROOT)).replace("\\", "/")
        m = msg_re.search(item.get("message", ""))
        if not m:
            offenders.append(f"{rel}: {item.get('message')}")
            continue
        func_name, score = m.group(1), int(m.group(2))
        key = f"{rel}:{func_name}"
        cap = grandfathered_caps.get(key, default_max)
        if score > cap:
            offenders.append(f"{key}: complexity {score} (cap {cap})")
    assert not offenders, (
        f"McCabe complexity budget exceeded; decompose into smaller pure helpers/stages: {offenders}"
    )


def test_deals_tracker_internal_layering():
    """Enforce acyclic layering inside deals_tracker/src (normalizer and db never import upper layers)."""
    forbidden_by_pkg = {
        "normalizer": {"analyzer", "analyzer_evaluators", "analyzer_history", "analyzer_scoring", "grouping", "formatter", "cli", "export_service"},
        "db": {"analyzer", "analyzer_evaluators", "analyzer_history", "analyzer_scoring", "formatter", "cli", "export_service"},
    }
    offenders = []
    for subpkg, forbidden in forbidden_by_pkg.items():
        base = REPO_ROOT / "deals_tracker" / "src" / subpkg
        for py_file in base.rglob("*.py"):
            rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    parts = [p for p in node.module.split(".") if p]
                    hit = next((p for p in parts if p in forbidden), None)
                    if hit:
                        offenders.append(f"{rel}:{node.lineno} imports upper layer {node.module}")
    assert not offenders, f"Internal deals_tracker layering violations: {offenders}"


def test_sql_mutations_restricted_to_db_package():
    """Ensure SQL write statements (.execute/.executemany) live inside deals_tracker/src/db/."""
    import re

    db_dir = (REPO_ROOT / "deals_tracker" / "src" / "db").resolve()
    sql_write_re = re.compile(r"^\s*(?:INSERT|UPDATE|DELETE\s+FROM|CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE)\b", re.IGNORECASE)
    offenders = []
    for root_dir in ("deals_tracker/src", "stack_engine", "app_automation/src"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if db_dir in py_file.resolve().parents:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"), filename=str(py_file))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("execute", "executemany")
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and sql_write_re.search(node.args[0].value)
                ):
                    rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
                    offenders.append(f"{rel}:{node.lineno}")
    assert not offenders, f"SQL write statement outside deals_tracker/src/db/: {offenders}"


def test_clean_search_term_single_source_of_truth():
    """Ensure sync_pipeline and shelf_price_lookup reuse normalizer.cleaner.clean_search_term."""
    sync_py = (REPO_ROOT / "deals_tracker" / "src" / "sync_pipeline.py").read_text(encoding="utf-8")
    assert "def _clean_query(" not in sync_py, (
        "sync_pipeline.py must reuse clean_search_term from normalizer.cleaner instead of defining _clean_query"
    )
    assert "clean_search_term" in sync_py

    shelf_py = (REPO_ROOT / "app_automation" / "src" / "bridge" / "shelf_price_lookup.py").read_text(encoding="utf-8")
    assert "def clean_search_term(" not in shelf_py, (
        "shelf_price_lookup.py must import clean_search_term from deals_tracker.src.normalizer.cleaner"
    )
    assert "from deals_tracker.src.normalizer.cleaner import clean_search_term" in shelf_py


def test_no_hardcoded_pixel_tap_fallbacks_in_app_automation():
    """Ensure app_automation/src/ uses dynamic bounds or app_point() ratios instead of hardcoded pixel taps."""
    import re

    offenders = []
    app_src = REPO_ROOT / "app_automation" / "src"
    pixel_offset_re = re.compile(r"\bapp_b\[\d\]\s*\+\s*\d{2,}")
    for py_file in app_src.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
        tree = ast.parse(text, filename=str(py_file))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tap_element"
                and len(node.args) >= 3
            ):
                x_arg, y_arg = node.args[1], node.args[2]
                if isinstance(x_arg, ast.Constant) and isinstance(x_arg.value, (int, float)):
                    if isinstance(y_arg, ast.Constant) and isinstance(y_arg.value, (int, float)):
                        offenders.append(f"{rel}:{node.lineno} literal tap_element({x_arg.value}, {y_arg.value})")
        for m in pixel_offset_re.finditer(text):
            offenders.append(f"{rel}: pixel offset `{m.group(0)}`")
    assert not offenders, (
        f"Hardcoded pixel coordinates found in app_automation/src/ (use app_point() ratios or dynamic bounds): {offenders}"
    )


def test_no_raw_badge_key_literals_outside_contracts_and_badges():
    """Ensure badge comparisons and badge= kwargs use contracts.badges.BadgeKey instead of raw strings."""
    from contracts.badges import BadgeKey

    known_badges = {b.value for b in BadgeKey}
    allowed_files = {
        (REPO_ROOT / "contracts" / "badges.py").resolve(),
        (REPO_ROOT / "deals_tracker" / "src" / "badges.py").resolve(),
    }

    def _is_badge_node(node: ast.AST) -> bool:
        return (
            (isinstance(node, ast.Name) and node.id == "badge")
            or (isinstance(node, ast.Attribute) and node.attr == "badge")
        )

    def _str_literals(node: ast.AST):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        return []

    offenders = []
    for root_dir in ("deals_tracker/src", "stack_engine", "app_automation/src"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if py_file.resolve() in allowed_files:
                continue
            rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
            tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Compare) and _is_badge_node(node.left):
                    for op, comp in zip(node.ops, node.comparators, strict=True):
                        if not isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)):
                            continue
                        for lit in _str_literals(comp):
                            if lit in known_badges:
                                offenders.append(f"{rel}:{node.lineno} raw badge literal {lit!r}")
                elif isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg == "badge" and isinstance(kw.value, ast.Constant) and kw.value.value in known_badges:
                            offenders.append(f"{rel}:{kw.value.lineno} raw badge kwarg {kw.value.value!r}")
    assert not offenders, (
        f"Raw BadgeKey string literal found; use contracts.badges.BadgeKey or ATL_BADGE_KEYS: {offenders}"
    )


def test_no_duplicate_canonical_regex_patterns():
    """Semantic AST check: prevent re-declaring exact canonical re.compile(...) patterns under a new name."""
    canonical_files = {
        (REPO_ROOT / "deals_tracker" / "src" / "normalizer" / "units.py").resolve(),
        (REPO_ROOT / "deals_tracker" / "src" / "normalizer" / "cleaner.py").resolve(),
        (REPO_ROOT / "deals_tracker" / "src" / "promo_patterns.py").resolve(),
    }

    def _extract_compiled_patterns(py_file: Path):
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"), filename=str(py_file))
        out = []
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "compile"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "re"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and len(node.args[0].value) >= 12
            ):
                out.append((node.lineno, node.args[0].value))
        return out

    canonical_patterns = {}
    for cfile in canonical_files:
        for _lineno, pat in _extract_compiled_patterns(cfile):
            canonical_patterns[pat] = str(cfile.relative_to(REPO_ROOT)).replace("\\", "/")

    offenders = []
    for root_dir in ("deals_tracker/src", "stack_engine"):
        for py_file in (REPO_ROOT / root_dir).rglob("*.py"):
            if py_file.resolve() in canonical_files:
                continue
            rel = str(py_file.relative_to(REPO_ROOT)).replace("\\", "/")
            for lineno, pat in _extract_compiled_patterns(py_file):
                if pat in canonical_patterns:
                    offenders.append(f"{rel}:{lineno} duplicates canonical pattern from {canonical_patterns[pat]}")
    assert not offenders, f"Duplicate canonical re.compile() pattern(s) detected: {offenders}"

