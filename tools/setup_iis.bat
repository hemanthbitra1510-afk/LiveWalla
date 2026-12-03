@echo off
setlocal enabledelayedexpansion
title NORIS - IIS Setup

REM ======================================================================
REM  Sets up IIS to serve camera streams.
REM  RIGHT-CLICK THIS FILE AND CHOOSE "RUN AS ADMINISTRATOR".
REM ======================================================================

set ROOT=D:\LiveStreaming
set SITE=NorisCameraLive
set PORT=8080
set APPCMD=%SystemRoot%\system32\inetsrv\appcmd.exe

echo.
echo  NORIS CCTV - IIS Setup
echo  ======================
echo   Folder : %ROOT%
echo   Port   : %PORT%
echo.

REM ---- must be administrator -------------------------------------------
net session >nul 2>&1
if errorlevel 1 (
  echo  [X] Not running as Administrator.
  echo.
  echo      Close this window, right-click the file,
  echo      and choose "Run as administrator".
  echo.
  pause
  exit /b 1
)
echo  [OK] Running as Administrator

REM ---- folder ----------------------------------------------------------
if not exist "%ROOT%" mkdir "%ROOT%"
echo  [OK] Folder ready

REM ---- is IIS installed? -----------------------------------------------
sc query W3SVC >nul 2>&1
if errorlevel 1 goto INSTALL_IIS
echo  [OK] IIS is already installed
goto CONFIGURE

:INSTALL_IIS
echo.
echo  Installing IIS - this takes a few minutes, please wait...
dism /online /enable-feature /featurename:IIS-WebServerRole     /all /norestart >nul 2>&1
dism /online /enable-feature /featurename:IIS-WebServer         /all /norestart >nul 2>&1
dism /online /enable-feature /featurename:IIS-CommonHttpFeatures /all /norestart >nul 2>&1
dism /online /enable-feature /featurename:IIS-StaticContent     /all /norestart >nul 2>&1
dism /online /enable-feature /featurename:IIS-ManagementConsole /all /norestart >nul 2>&1

sc query W3SVC >nul 2>&1
if errorlevel 1 (
  echo  [X] IIS did not install.
  echo      Open "Turn Windows features on or off" and tick:
  echo        Internet Information Services
  echo          - World Wide Web Services - Common HTTP Features - Static Content
  echo          - Web Management Tools - IIS Management Console
  echo.
  pause
  exit /b 1
)
echo  [OK] IIS installed

:CONFIGURE
if not exist "%APPCMD%" (
  echo  [X] IIS management tool missing. Restart the PC and run this again.
  pause
  exit /b 1
)

REM ---- website ---------------------------------------------------------
"%APPCMD%" list site /name:"%SITE%" >nul 2>&1
if errorlevel 1 (
  "%APPCMD%" add site /name:"%SITE%" /bindings:http/*:%PORT%: /physicalPath:"%ROOT%" >nul 2>&1
  if errorlevel 1 (
    echo  [!] Port %PORT% may already be in use by another site.
  ) else (
    echo  [OK] Website created on port %PORT%
  )
) else (
  "%APPCMD%" set vdir "%SITE%/" /physicalPath:"%ROOT%" >nul 2>&1
  echo  [OK] Website already existed - folder re-pointed to %ROOT%
)

REM ---- video file types ------------------------------------------------
"%APPCMD%" set config /section:staticContent /-[fileExtension='.m3u8'] >nul 2>&1
"%APPCMD%" set config /section:staticContent /+[fileExtension='.m3u8',mimeType='application/vnd.apple.mpegurl'] >nul 2>&1
"%APPCMD%" set config /section:staticContent /-[fileExtension='.ts'] >nul 2>&1
"%APPCMD%" set config /section:staticContent /+[fileExtension='.ts',mimeType='video/mp2t'] >nul 2>&1
echo  [OK] Video file types registered

REM ---- firewall --------------------------------------------------------
netsh advfirewall firewall delete rule name="NORIS CCTV %PORT%" >nul 2>&1
netsh advfirewall firewall add rule name="NORIS CCTV %PORT%" dir=in action=allow protocol=TCP localport=%PORT% >nul 2>&1
echo  [OK] Firewall opened for port %PORT%

REM ---- start ------------------------------------------------------------
"%APPCMD%" start site /site.name:"%SITE%" >nul 2>&1
net start W3SVC >nul 2>&1
echo  [OK] Web server running

echo.
echo  ======================================================
echo   Done.
echo.
echo   Test it now in a browser on this PC:
echo     http://localhost:%PORT%/
echo.
echo   Once a camera is streaming, its address is:
echo     http://localhost:%PORT%/[stream name]/index.m3u8
echo  ======================================================
echo.
pause
