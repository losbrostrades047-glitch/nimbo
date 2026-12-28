@echo off
rem Ensena a Nimbo como dices "Nimbo, despierta". No se graba el sonido.
chcp 65001 >nul
title Entrenar la voz de Nimbo
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0escucha\clap_launcher.py" --entrenar-voz
pause
