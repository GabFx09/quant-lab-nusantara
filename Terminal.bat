@echo off
title Quant Lab Terminal - biarkan jendela ini terbuka
cd /d "%~dp0"
set ARG=
set N=0
:mulai
python -m terminal.server %ARG%
set KODE=%errorlevel%
if %KODE%==0 goto selesai
if %KODE%==-1073741510 goto selesai
set /a N+=1
if %N% GEQ 20 goto selesai
echo.
echo Server berhenti sendiri (kode %KODE%). Dinyalakan lagi otomatis, percobaan %N% dari 20...
timeout /t 3 /nobreak >nul
set ARG=--no-browser
goto mulai
:selesai
echo Catatan server: data_cache\terminal.log
pause
