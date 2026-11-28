@echo off
rem Northcharts on this computer, no sign-in. Starts the server if it is not running, then opens the Desk.
set NORTHCHART_LOCAL=1
set DATA_DIR=C:\Users\TECH\Dev\signal-desk
set PORT=8899
cd /d C:\Users\TECH\Dev\northcharts-local
powershell -NoProfile -Command "if (-not (Get-NetTCPConnection -LocalPort 8899 -State Listen -ErrorAction SilentlyContinue)) { Start-Process -WindowStyle Hidden -FilePath python -ArgumentList 'xauusd_trader.py' -WorkingDirectory 'C:\Users\TECH\Dev\northcharts-local'; Start-Sleep -Seconds 4 }"
start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --profile-directory=Default --app=http://localhost:8899/
