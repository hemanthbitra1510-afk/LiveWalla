@echo off
title Build NorisVue installer and update
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File build_installer.ps1
if errorlevel 1 (echo. & echo  Build failed - check the messages above.)
echo.
pause
