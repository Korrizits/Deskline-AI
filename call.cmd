@echo off
cd /d "%~dp0"
if exist .local\quiet (
    echo Quiet mode is on. No call placed.
    exit /b 0
)
echo call>.local\ring
