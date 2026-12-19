# Web Frontend - Agent Guidelines

`web/` is mirrored/synced with `deals_tracker/web/`. Full deployment docs: [../docs/deployment.md](../docs/deployment.md).

## Local Rules

1. **GitHub Pages Deployment via `gh-pages`**: Hosted from the `gh-pages` branch (assets at root).
   - Auto-deploys via `.github/workflows/deploy_web.yml` on pushes to `main` modifying `web/**`.
   - Manual/local deploy:
     ```powershell
     .\deals_tracker\scripts\deploy_web.ps1
     ```
2. **Push Only When Verified**: Only commit and push web changes to `main` and `gh-pages` when verified and ready for production.
3. **No Heavy Runtime Dependencies**: Keep the client vanilla HTML/CSS/JS with no build steps or heavy frameworks, compatible with modern mobile and desktop browsers.
