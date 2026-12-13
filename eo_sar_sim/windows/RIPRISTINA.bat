@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ripristina.ps1" %*
pause
