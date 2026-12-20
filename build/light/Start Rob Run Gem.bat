@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (
  echo Python mangler. Installer det fra https://www.python.org/downloads/
  echo og saet flueben i "Add python.exe to PATH". Start derefter denne fil igen.
  pause
  exit /b
)
if not exist ".venv\Scripts\pythonw.exe" (
  echo Foerste gang: goer klar, det tager et minut ...
  python -m venv .venv || (echo FEJL: kunne ikke oprette miljoe. & pause & exit /b)
)
if not exist ".venv\klar.txt" (
  .venv\Scripts\python -m pip install -q --disable-pip-version-check --only-binary=:all: -r app\requirements.txt || (echo FEJL: installationen mislykkedes. Tag et billede af teksten og send det. & pause & exit /b)
  .venv\Scripts\python -m pip install -q --disable-pip-version-check --only-binary=:all: dxcam >nul 2>nul
  echo ok> .venv\klar.txt
)
start "" ".venv\Scripts\pythonw.exe" launcher.py %*
