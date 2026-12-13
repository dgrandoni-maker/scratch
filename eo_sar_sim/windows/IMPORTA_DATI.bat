@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0importa_dati.ps1" %*
pause
