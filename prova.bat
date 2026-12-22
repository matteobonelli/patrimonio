@echo off
rem Doppio clic per eseguire tutti i test dell'app (non usano Internet ne' i tuoi dati).
cd /d "%~dp0"
python prova.py %*
pause
