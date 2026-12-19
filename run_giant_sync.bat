@echo off
setlocal enabledelayedexpansion

:: Navigate to deals_tracker directory
cd /d "%~dp0"

:: Ensure logs directory exists
if not exist "logs" mkdir "logs"

set LOGFILE=%~dp0logs\giant_weekly_sync.log

:: Rotate log if larger than 5MB
if exist "%LOGFILE%" (
    for %%I in ("%LOGFILE%") do (
        if %%~zI gtr 5242880 (
            if exist "%LOGFILE%.4" del "%LOGFILE%.5" 2>nul & move /y "%LOGFILE%.4" "%LOGFILE%.5" 2>nul
            if exist "%LOGFILE%.3" move /y "%LOGFILE%.3" "%LOGFILE%.4" 2>nul
            if exist "%LOGFILE%.2" move /y "%LOGFILE%.2" "%LOGFILE%.3" 2>nul
            if exist "%LOGFILE%.1" move /y "%LOGFILE%.1" "%LOGFILE%.2" 2>nul
            move /y "%LOGFILE%" "%LOGFILE%.1" 2>nul
        )
    )
)

echo ================================================================== >> "%LOGFILE%"
echo --- Starting Giant Lewisburg Weekly Deals Sync: %DATE% %TIME% --- >> "%LOGFILE%"
echo ================================================================== >> "%LOGFILE%"

:: Locate Python interpreter (prefer virtualenv with Playwright)
set PYTHON_EXE=py
if exist "%~dp0..\app_automation\.venv\Scripts\python.exe" (
    set PYTHON_EXE="%~dp0..\app_automation\.venv\Scripts\python.exe"
) else if exist "%~dp0.venv\Scripts\python.exe" (
    set PYTHON_EXE="%~dp0.venv\Scripts\python.exe"
)

:: 1. Sync Giant weekly ad and calculate BxGy prices into database (retries daily if in fallback state)
set SYNC_OUT=%TEMP%\giant_sync_out.txt
%PYTHON_EXE% -u -m src.cli sync --store giant --if-needed > "%SYNC_OUT%" 2>&1
set SYNC_CODE=%ERRORLEVEL%
type "%SYNC_OUT%" >> "%LOGFILE%"

if %SYNC_CODE% neq 0 (
    echo [ERROR] Giant sync failed with exit code %SYNC_CODE% >> "%LOGFILE%"
    %PYTHON_EXE% "%~dp0..\ops_queue.py" report --key deals_tracker.giant_sync --component deals_tracker --severity warning --summary "Giant weekly sync failed (exit %SYNC_CODE%)." --details "See deals_tracker/logs/giant_weekly_sync.log" >nul 2>&1
    del "%SYNC_OUT%" 2>nul
    exit /b %SYNC_CODE%
)
%PYTHON_EXE% "%~dp0..\ops_queue.py" resolve --key deals_tracker.giant_sync --note "Giant sync completed." >nul 2>&1

findstr /C:"[SKIP] Sync not needed" "%SYNC_OUT%" >nul
if %ERRORLEVEL% equ 0 if exist "web\deals.json" (
    echo Skipping web/deals.json export and git push because circular is already up to date. >> "%LOGFILE%"
    del "%SYNC_OUT%" 2>nul
    echo --- Finished Giant Sync at %DATE% %TIME% --- >> "%LOGFILE%"
    exit /b 0
)
del "%SYNC_OUT%" 2>nul

:: 2. Export latest evaluated deals to web/deals.json
%PYTHON_EXE% -u -m src.cli export --store giant --format json --output web/deals.json >> "%LOGFILE%" 2>&1

:: 3. Git commit and push if web/deals.json or database changed
git add web/deals.json src/giant_grid_fetcher.py src/cli.py >> "%LOGFILE%" 2>&1
git diff --staged --quiet
if errorlevel 1 (
    echo Staged changes detected in web/deals.json. Committing and pushing to main and gh-pages... >> "%LOGFILE%"
    git commit -m "chore(web): auto-update Giant Lewisburg deals with solved BxGy prices [skip ci]" >> "%LOGFILE%" 2>&1
    git pull --rebase --autostash origin main >> "%LOGFILE%" 2>&1
    git push origin main >> "%LOGFILE%" 2>&1
    if errorlevel 1 (
        echo [WARN] Failed to push deals_tracker main branch to origin. >> "%LOGFILE%"
        %PYTHON_EXE% "%~dp0..\ops_queue.py" report --key deals_tracker.giant_git_push --component deals_tracker --severity warning --summary "deals_tracker git push to origin/main failed during Giant sync." --details "See deals_tracker/logs/giant_weekly_sync.log" >nul 2>&1
    ) else (
        %PYTHON_EXE% "%~dp0..\ops_queue.py" resolve --key deals_tracker.giant_git_push --note "Pushed deals_tracker main to origin." >nul 2>&1
    )

    :: Push web folder directly to gh-pages branch for instant live web app update
    for /f "tokens=*" %%T in ('git subtree split --prefix web main') do set SUBTREE_HASH=%%T
    git push origin !SUBTREE_HASH!:refs/heads/gh-pages --force >> "%LOGFILE%" 2>&1
    if errorlevel 1 (
        echo [WARN] Failed to push web subtree to gh-pages. >> "%LOGFILE%"
    ) else (
        echo Pushed updated deals to gh-pages. >> "%LOGFILE%"
    )
) else (
    echo web/deals.json is already up to date. No push needed. >> "%LOGFILE%"
)

echo --- Finished Giant Sync at %DATE% %TIME% --- >> "%LOGFILE%"
exit /b 0
