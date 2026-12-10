@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  set "PYTHON_CMD=python"
) else (
  set "PYTHON_CMD=py -3"
)
%PYTHON_CMD% -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11 vagy ujabb szukseges'"
if errorlevel 1 goto failed
if not exist ".venv\Scripts\python.exe" (
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import tkinter, flopy, matplotlib, shapely, openpyxl"
if errorlevel 1 goto failed
echo.
echo Telepites kesz. Inditas: INDITAS.bat
exit /b 0
:failed
echo.
echo A telepites nem sikerult. Python 3.11+ es internetkapcsolat szukseges.
echo A python.org Windows-telepitojeben a Tcl/Tk komponens is legyen kijelolve.
pause
exit /b 1
