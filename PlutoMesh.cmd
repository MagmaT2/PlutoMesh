@echo off
cd /d "%~dp0"
title PlutoMesh
python app.py
if errorlevel 1 pause
