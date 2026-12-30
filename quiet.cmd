@echo off
cd /d "%~dp0"
if not exist .local mkdir .local
echo Quiet mode enabled>.local\quiet
echo Deskline calling is paused. Use wake.cmd to resume.
