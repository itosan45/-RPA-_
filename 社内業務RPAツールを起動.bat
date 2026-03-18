@echo off
cd /d "%~dp0"

set CHROME_PATH="C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist %CHROME_PATH% set CHROME_PATH="C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
set CRM_URL=https://nuc.k-system2.com/

if exist %CHROME_PATH% (
    start "" %CHROME_PATH% --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\Google\Chrome\RPA-Profile" --no-first-run --no-default-browser-check --new-window "%CRM_URL%"
    timeout /t 2 /nobreak >nul
)

start "" "%LocalAppData%\Programs\Python\Python312\pythonw.exe" "%~dp0src\main.pyw"
exit
