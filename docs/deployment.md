# Static Web Frontend & GitHub Pages Deployment Guide

## Overview
The static web frontend (`web/`) is hosted on GitHub Pages from the **`gh-pages` branch** of the repository:
- Remote Repository: `https://github.com/coolguy157/weekly-deals-tracker.git`
- Root Assets: HTML/CSS/JS and `deals.json` live directly at the root of the `gh-pages` branch.

## Repository Topology
- `deals_tracker/` is its own **nested Git repository** (`deals_tracker/.git`), separate from the monorepo root.
- Run Git commands targeting `main` / `gh-pages` or `web/` deploys from inside `deals_tracker/`.
- SQLite databases (`data/deals.db`, `data/giant_deals.db`) live at the **monorepo root** `data/` directory and must **not** be committed to `deals_tracker` Git.

---

## Deployment Workflows

### 1. Automated GitHub Actions Workflow
The `.github/workflows/deploy_web.yml` workflow automatically triggers on any push to `main` modifying `web/**`.
- Uses `fetch-depth: 0` and `peaceiris/actions-gh-pages`.
- Safely extracts the contents of `web/` to the root of `gh-pages`.

### 2. Direct Deploy via PowerShell Script
To deploy UI updates directly or test deployment from your local workstation:
```powershell
.\deals_tracker\scripts\deploy_web.ps1
```

### 3. Manual Subtree Split & Push
If deploying without the helper script, execute the git subtree push manually:
```powershell
cd deals_tracker
$tree = git subtree split --prefix web main
git push origin "${tree}:refs/heads/gh-pages"
```

---

## Pre-Deployment Verification
Never push untested web changes:
1. Generate the latest JSON export:
   ```powershell
   python -m deals_tracker.src.cli export --format json --output web/deals.json
   ```
2. Verify formatting and data integrity before pushing.
