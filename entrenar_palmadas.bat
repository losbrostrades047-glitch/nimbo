@echo off
rem Ensena a Nimbo como suenan tus palmadas. No se graba el sonido.
chcp 65001 >nul
title Entrenar palmadas de Nimbo
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0escucha\clap_launcher.py" --entrenar
pause
