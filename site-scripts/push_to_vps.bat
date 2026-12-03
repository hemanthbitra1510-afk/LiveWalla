@echo off
REM ============================================================
REM  NORIS CCTV - PUSH a camera to the VPS (remote preview)
REM
REM  Pulls the camera's RTSP and PUSHES it to MediaMTX on the VPS.
REM  Once this runs, the stream is playable from ANYWHERE at:
REM     https://stream.norissolutions.com:8888/<STREAM>/index.m3u8
REM
REM  This is SEPARATE from your local IIS relay. You can run both:
REM  IIS serves the LAN, this serves the internet. Or run only this.
REM
REM  Run in CMD (not PowerShell) because of the & in the RTSP URL.
REM ============================================================

REM ---- edit these ----
set STREAM=nspldammaiguda_cam2
set RTSP=rtsp://admin:Admin.123%%24@192.168.0.12:554/cam/realmonitor?channel=1&subtype=0
set VPS=stream.norissolutions.com
set VPS_RTSP_PORT=8554
REM --------------------

title NORIS PUSH %STREAM%
:loop
echo Pushing %STREAM% to %VPS%:%VPS_RTSP_PORT% ...
REM -c copy = no transcode (near-zero CPU). Re-publishes to MediaMTX over RTSP.
ffmpeg -rtsp_transport tcp -fflags +genpts -i "%RTSP%" ^
  -c copy -f rtsp -rtsp_transport tcp ^
  "rtsp://%VPS%:%VPS_RTSP_PORT%/%STREAM%"
echo push stopped - restarting in 5s...
timeout /t 5 /nobreak >nul
goto loop
