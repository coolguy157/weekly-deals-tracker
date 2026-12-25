# Web Frontend - Agent Guidelines

`web/` is mirrored/synced with `deals_tracker/web/`. Full deployment docs: [../docs/deployment.md](../docs/deployment.md).

## Local Rules

1. **GitHub Pages Deployment via `gh-pages`**: Built `web/dist/` is served from `gh-pages` root (never commit `node_modules/` or `dist/`).
   - Auto-deploys via `.github/workflows/deploy_web.yml` on pushes to `main` touching `web/**`.
   - Local verify / publish:
     ```powershell
     .\deals_tracker\scripts\deploy_web.ps1 -DryRun   # test + build + verify only
     .\deals_tracker\scripts\deploy_web.ps1           # build + publish dist/ to gh-pages
     ```
2. **Push Only When Verified**: Only commit and push web changes to `main` and `gh-pages` when verified.
3. **Vite + TypeScript Frontend**: Source lives in `src/` (`types.ts`, `main.ts`, `lib/*.ts`); `deals.json` and `manifest.json` stay at `web/` root and copy into `dist/` on build. Keep runtime framework-free; run `npm test` and `npm run build` (`tsc --noEmit && vite build`).
