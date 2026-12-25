# Build, verify, and deploy deals_tracker/web (Vite + TypeScript) to GitHub Pages (gh-pages branch).
# Usage:
#   .\deals_tracker\scripts\deploy_web.ps1 -DryRun   # Build, test, and verify dist/ without pushing
#   .\deals_tracker\scripts\deploy_web.ps1           # Build, test, verify, and push dist/ to origin/gh-pages
param(
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$DealsTrackerRoot = Split-Path -Parent $PSScriptRoot
$WebRoot = Join-Path $DealsTrackerRoot "web"
$DistDir = Join-Path $WebRoot "dist"

Write-Host "--- [WEB DEPLOY] | mode=$(if ($DryRun) { 'dry-run' } else { 'publish' }) ---"

Push-Location $WebRoot
try {
    if (-not (Test-Path (Join-Path $WebRoot "node_modules"))) {
        Write-Host "Installing npm dependencies..."
        npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed with exit code $LASTEXITCODE" }
    }

    Write-Host "Running Vitest unit tests..."
    npm test
    if ($LASTEXITCODE -ne 0) { throw "npm test failed with exit code $LASTEXITCODE" }

    Write-Host "Running TypeScript check and Vite production build..."
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}

$RequiredFiles = @("index.html", "deals.json", "manifest.json")
foreach ($file in $RequiredFiles) {
    $fullPath = Join-Path $DistDir $file
    if (-not (Test-Path $fullPath)) {
        throw "Missing required dist artifact: $fullPath"
    }
}

$AssetCount = (Get-ChildItem -Path $DistDir -Recurse -File).Count
Write-Host "Verified dist/ bundle ($AssetCount files ready)."

if ($DryRun) {
    Write-Host "--- [WEB DEPLOY] | status=dry-run-ok (nothing pushed) ---"
    exit 0
}

# Publish dist/ to gh-pages using an isolated temporary worktree so main is untouched.
$TempWorktree = Join-Path ([System.IO.Path]::GetTempPath()) ("deals-gh-pages-" + [guid]::NewGuid().ToString("N").Substring(0, 8))

Push-Location $DealsTrackerRoot
try {
    git fetch origin gh-pages
    if ($LASTEXITCODE -ne 0) { throw "git fetch origin gh-pages failed" }

    git worktree add --detach $TempWorktree origin/gh-pages
    if ($LASTEXITCODE -ne 0) { throw "git worktree add failed" }

    # Replace tracked files in worktree with fresh dist/ contents
    Get-ChildItem -Path $TempWorktree -Force | Where-Object { $_.Name -ne ".git" } | Remove-Item -Recurse -Force
    Copy-Item -Path (Join-Path $DistDir "*") -Destination $TempWorktree -Recurse -Force

    Push-Location $TempWorktree
    try {
        git add -A
        $changes = git status --porcelain
        if (-not $changes) {
            Write-Host "No changes in dist/ compared to origin/gh-pages. Nothing to push."
            exit 0
        }

        git commit -m "deploy: build & sync Vite web dist to GitHub Pages [skip ci]"
        if ($LASTEXITCODE -ne 0) { throw "git commit failed" }

        git push origin HEAD:refs/heads/gh-pages
        if ($LASTEXITCODE -ne 0) { throw "git push failed" }

        Write-Host "--- [WEB DEPLOY] | status=published ---"
    }
    finally {
        Pop-Location
    }
}
finally {
    if (Test-Path $TempWorktree) {
        git worktree remove --force $TempWorktree 2>$null | Out-Null
    }
    Pop-Location
}
