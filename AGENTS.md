# Deals Tracker - Agent Guidelines

Docs:
- Architecture & Normalizer: [deals_tracker_documentation.txt](deals_tracker_documentation.txt)
- Review Queue & Quarantine: [docs/review_queue.md](docs/review_queue.md)
- Web & GitHub Pages Deployment: [docs/deployment.md](docs/deployment.md) (rules in [web/AGENTS.md](web/AGENTS.md))
- Verification & shared rules (scratchpad, no `python -c`, `DealsDatabase`): see root [AGENTS.md](../AGENTS.md).

---

## Local Rules

1. **Anomalies & Quarantine**: Suspect prices ($< \$0.20/\text{lb}$ meat or $> \$200$) are quarantined and surfaced in `python ops_queue.py check` (`deals_tracker.pending_review_queue`). Inspect with `python -m deals_tracker.src.cli queue list` (see [docs/review_queue.md](docs/review_queue.md)). When resolving with `queue fix`, `--should-test {yes,no}` and `--notes` are mandatory; if `--should-test yes` (required for any parser/normalizer bug), fix the upstream code, add a regression test in `deals_tracker/tests/`, and pass `--test-name`.
2. **Default to Resolutions**: Fix parsing or normalization errors directly in code, re-sync or re-normalize, and verify with tests.
3. **Bug Investigation & Regression Flow** (for pasted CLI anomalies, grouping leaks, or false ATLs):
   - **Inspect the exact row/group** in `deals_tracker/scratch/` (`DealEvaluation`, `raw_title`, `ad_title`, `group_key`, and historical rows) rather than guessing from truncated terminal output.
   - **Trace upstream** (`normalizer` → `db/analytics` → `analyzer` → `grouping` → `formatter`) to find where the bad text or badge originated.
   - **Fix structurally**: Keep `grouping.py`, `db/analytics.py`, and `rules.py` free of one-off hacks. Fix in order: general parser/expander → `vocabulary.py` tables (`BRAND_ALIASES`, `BRAND_CONTINUATION_MODIFIERS`) → declarative tables in `rules.py` → `_PROPRIETARY_PROMO_OVERRIDES` only for un-derivable promo names. Store/app-specific SKU facts (sizes, variants) belong in the app enrichment layer or `deals.db`, not hardcoded in `rules.py`.
   - **Audit new filter/banner rules against `data/deals.db` first**: Before adding any rule that drops, rewrites, or reclassifies rows, run it read-only in `deals_tracker/scratch/` against `data/deals.db` (`get_deals_for_audit()`) and inspect every flagged row—separating true positives (historical bugs) from false positives (overbroad rules). Add both positive and negative regression cases to `deals_tracker/tests/`.
   - **Add a regression test** in `deals_tracker/tests/` covering the exact failure case, run `pytest` + `ruff`, and clean up `deals_tracker/scratch/`.
4. **Nested Git Repo**: Never run monorepo-root `git` commands assuming they manage `deals_tracker/`, and never stage `*.db` files in `deals_tracker` (see [docs/deployment.md](docs/deployment.md)).

---

## Key Commands

```powershell
# Sync Tom Thumb / Flipp API
python -m deals_tracker.src.cli sync --zip 75001

# Sync Giant Food Stores
.\deals_tracker\run_giant_sync.bat

# Review queue & quarantine
python -m deals_tracker.src.cli queue list

# Export deals to JSON
python -m deals_tracker.src.cli export --format json --output web/deals.json
```
