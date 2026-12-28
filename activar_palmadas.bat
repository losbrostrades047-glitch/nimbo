@echo off
rem Arranca el detector de palmadas ahora y cada vez que se inicie sesion en Windows.
set "NIMBO=%~dp0"
powershell -NoProfile -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:APPDATA + '\Microsoft\Windows\Start Menu\Programs\Startup\Nimbo Palmadas.lnk'); $s.TargetPath = $env:NIMBO + '.venv\Scripts\pythonw.exe'; $s.Arguments = [char]34 + $env:NIMBO + 'escucha\clap_launcher.py' + [char]34; $s.WorkingDirectory = $env:NIMBO; $s.Description = 'Despierta a Nimbo con dos palmadas'; $s.Save()"
if errorlevel 1 (echo No se ha podido crear el acceso directo. & pause & exit /b 1)
start "" "%NIMBO%.venv\Scripts\pythonw.exe" "%NIMBO%escucha\clap_launcher.py"
echo Palmadas activadas.
timeout /t 4 >nul 2>nul
exit /b 0
