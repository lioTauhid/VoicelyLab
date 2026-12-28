@echo off
rem Opens VoicelyLab. The first time it also installs what the app needs. Safe to run again.
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "UV_HTTP_TIMEOUT=120"

where uv >nul 2>nul
if not errorlevel 1 goto parts
echo Installing uv, the Python installer this app uses...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
where uv >nul 2>nul
if errorlevel 1 goto failed

:parts
rem An environment copied from another computer does not work here, so make a new one.
if exist ".venv" if not exist ".venv\Scripts\python.exe" rmdir /s /q ".venv"
echo Checking the app's parts (about 600 MB to download the first time)...
set "TRIES=0"
:again
uv sync --frozen --no-dev
if not errorlevel 1 goto start
set /a TRIES+=1
if %TRIES% lss 5 echo The connection dropped. Trying again...& goto again
goto failed

:start
start "" ".venv\Scripts\pythonw.exe" -m kontholab
exit /b 0

:failed
echo.
echo The setup did not finish. Check the internet connection and run this file again.
pause
exit /b 1
