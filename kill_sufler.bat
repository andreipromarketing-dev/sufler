@echo off
title Sufler - emergency stop
if exist "%~dp0sufler.pid" goto DOKILL
echo Sufler is not running, no sufler.pid here.
echo Folder is %~dp0
pause
exit /b 0
:DOKILL
for /f "usebackq" %%p in ("%~dp0sufler.pid") do taskkill /PID %%p /F
del "%~dp0sufler.pid"
echo Done. Sufler closed.
pause
