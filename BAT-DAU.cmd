@echo off
setlocal
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
py -3 -I -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -I -X utf8 manager.py
  goto end
)
if exist "%LOCALAPPDATA%\Programs\Python\Python315\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python315\python.exe" -I -X utf8 manager.py
  goto end
)
python -I -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 (
  echo Can Python 3.10 tro len. Xem https://www.python.org/downloads/windows/
  goto end
)
python -I -X utf8 manager.py
:end
popd
pause
