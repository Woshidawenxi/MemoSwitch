@echo off
cd /d "%~dp0"
python -B -X utf8 -m memoswitch recover
if errorlevel 1 pause
