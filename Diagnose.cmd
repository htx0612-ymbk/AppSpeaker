@echo off
cd /d "%~dp0"
"runtime\python.exe" -m unittest -v
"runtime\python.exe" -c "import speaker as s; print('Player:', s.PLAYER); c=s.Cable(); print('Cable:',c.rate, c.check() or 'OK')"
pause
