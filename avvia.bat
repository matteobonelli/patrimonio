@echo off
rem Doppio clic per avviare Patrimonio su Windows.
cd /d "%~dp0"
python avvia.py %*
if errorlevel 1 pause
