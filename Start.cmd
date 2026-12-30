@echo off
setlocal
set "site=%~dp0docs\index.html"

if not exist "%site%" (
    echo Website file not found: "%site%"
    pause
    exit /b 1
)

start "" "%site%"
if errorlevel 1 (
    echo CI Triage Agent could not open the website in the default browser.
    pause
    exit /b 1
)
exit /b 0
