@echo off
rem Startet die Einrichtung fuer Windows. Optionen werden durchgereicht, siehe docs\windows.md
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\windows\installieren.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%~1"=="-OhneRueckfragen" pause
exit /b %RC%
