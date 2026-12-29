@echo off
title Build NorisVue Setup
rem Run from this folder even when started with "Run as administrator".
cd /d "%~dp0"
echo.
echo  Building NorisVue.exe
echo  =====================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo  Python is not installed.
  echo  Get it from https://www.python.org/downloads/
  echo  During setup, tick "Add Python to PATH".
  echo.
  pause
  exit /b 1
)

echo  Installing the build tool...
python -m pip install --quiet --upgrade pyinstaller pillow
echo.
echo  Building (this takes a minute)...
python -m PyInstaller --noconfirm --onefile --windowed --clean --uac-admin --name NorisVue ^
  --add-data "monitoring.png;." --icon noris.ico --version-file version_info.txt noris_setup.py

echo.
rem Check the build's own result: an older NorisVue.exe may already be in dist.
if errorlevel 1 (
  echo  Build failed - check the messages above.
) else (
  echo  Done.  Your app is here:  dist\NorisVue.exe
  echo  Copy that single file to any camera PC.
  echo  The live preview uses ffmpeg, which the app installs if it is missing.
)
echo.
pause
