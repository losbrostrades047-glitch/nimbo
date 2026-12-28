@echo off
if not exist "%~dp0.venv\Scripts\pythonw.exe" (echo Primero abre instalar.bat & pause & exit /b 1)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0escucha\clap_launcher.py" --abrir
