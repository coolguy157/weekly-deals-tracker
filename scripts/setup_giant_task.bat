@echo off
:: Ensure administrator privileges
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Requesting Administrator elevation...
    powershell -Command "Start-Process cmd.exe -ArgumentList '/c `"%~f0`"' -Verb RunAs"
    exit /b
)

echo ==================================================================
echo  Registering Giant Weekly Deals Sync Task (Workstation Unlock / Lid Open)
echo ==================================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_giant_task.ps1"
echo.
pause
