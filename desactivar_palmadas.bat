@echo off
rem Para el detector de palmadas y evita que arranque con Windows.
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Nimbo Palmadas.lnk" 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'python%%' and CommandLine like '%%clap_launcher.py%%'\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Palmadas desactivadas. Para volver a usarlas: activar_palmadas.bat
timeout /t 4 >nul 2>nul
exit /b 0
