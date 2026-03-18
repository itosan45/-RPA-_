@echo off
cd /d "%~dp0"
start "" "%LocalAppData%\Programs\Python\Python312\pythonw.exe" "%~dp0src\main.pyw"
exit
