@echo off
cd /d "%~dp0vision"
if not exist logs mkdir logs
".venv\Scripts\python.exe" -X utf8 panel.py 2>>logs\panel-errors.log
if errorlevel 1 pause
