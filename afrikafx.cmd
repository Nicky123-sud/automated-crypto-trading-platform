@echo off
rem Run AfrikaFX on this computer, in practice mode only. In PowerShell, from this folder:
rem   .\afrikafx.cmd start    .\afrikafx.cmd status    .\afrikafx.cmd stop
rem See docs\operations\RUN_IN_BROWSER.md
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo PROBLEM: uv is not installed, or this window was opened before it was installed.
  echo WHAT TO DO: run   winget install --id=astral-sh.uv -e   then open a new PowerShell window.
  exit /b 1
)
uv run --quiet --locked --python 3.12 python scripts\afrikafx.py %*
exit /b %ERRORLEVEL%
