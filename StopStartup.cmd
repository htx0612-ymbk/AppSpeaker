@echo off
cd /d "%~dp0"
"runtime\python.exe" -c "from speaker import startup; startup(False)"
pause
