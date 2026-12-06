@echo off
rem Double-click to start DEVFACTORY (sets itself up on first run).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
if errorlevel 1 pause
