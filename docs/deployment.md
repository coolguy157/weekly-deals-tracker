# Web Frontend & GitHub Pages Deployment Guide

## Overview
The frontend in `deals_tracker/web/` is a **Vite + TypeScript + Vitest** app that builds static assets into `web/dist/`. GitHub Pages serves `dist/` from the root of the **`gh-pages` branch**:
- Remote Repository: `https://github.com/coolguy157/weekly-deals-tracker.git`
- Runtime data (`deals.json`, `manifest.json`) stays at `web/` root and is copied automatically into `web/dist/` during `npm run build`.

## Repository Topology
- `deals_tracker/` is its own **nested Git repository** (`deals_tracker/.git`), separate from the monorepo root.
- `web/node_modules/` and `web/dist/` are gitignored and never committed to `main`.
- SQLite databases (`data/deals.db`) live at the **monorepo root** and must **not** be committed to `deals_tracker` Git.

---

## Simplified Deployment Workflows

### 1. Test / Verify Locally (No Push)
```powershell
.\deals_tracker\scripts\deploy_web.ps1 -DryRun
```
Runs `npm test` (Vitest), `npm run build` (`tsc --noEmit && vite build`), and checks that `dist/index.html`, `dist/deals.json`, and `dist/manifest.json` exist.

### 2. Deploy Directly from Workstation
```powershell
.\deals_tracker\scripts\deploy_web.ps1
```
Builds and tests `web/dist/`, then publishes it to `origin/gh-pages` via an isolated temporary git worktree (does not touch `main`).

### 3. Automated GitHub Actions Workflow
`.github/workflows/deploy_web.yml` runs automatically on pushes to `main` modifying `web/**`:
1. Checks out `deals_tracker` and sets up Node.js 22.
2. Runs `npm ci && npm test && npm run build` inside `web/`.
3. Publishes `./web/dist` to `gh-pages` via `peaceiris/actions-gh-pages`.

---

## Pre-Deployment Data Refresh
If you also want fresh weekly circular data in the deploy:
```powershell
python -m deals_tracker.src.cli export --format json --output web/deals.json
.\deals_tracker\scripts\deploy_web.ps1 -DryRun
```
