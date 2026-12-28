@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "URS_PYTHON="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "URS_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined URS_PYTHON if exist "%ProgramFiles%\Python312\python.exe" set "URS_PYTHON=%ProgramFiles%\Python312\python.exe"
if not defined URS_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "URS_PYTHON=%~dp0.venv\Scripts\python.exe"
if defined URS_PYTHON (
  "%URS_PYTHON%" windows_setup.py
) else (
  py -3.12 windows_setup.py
)
if errorlevel 1 pause
endlocal
