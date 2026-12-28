@echo off
chcp 65001 >nul
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
echo.
echo  Esto hace dos cosas en el firewall de Windows:
echo   1. Abre el puerto 8800, solo para tu wifi y Tailscale.
echo   2. Desactiva las reglas que bloquean las conexiones entrantes al Python de Nimbo.
echo      Lo que no sea el puerto 8800 sigue cerrado, salvo que otra regla lo permita.
echo.
choice /c SN /m " Quieres seguir"
if errorlevel 2 exit /b
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; try { $py = $(if (Test-Path -LiteralPath '%~dp0.venv\pyvenv.cfg') { (Get-Content -LiteralPath '%~dp0.venv\pyvenv.cfg' | Where-Object { $_ -like 'home = *' }).Substring(7) + '\python.exe' } else { '%~dp0.venv\Scripts\python.exe' }); Get-NetFirewallApplicationFilter -Program $py -ErrorAction SilentlyContinue | Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } | Disable-NetFirewallRule; Remove-NetFirewallRule -Name 'NimboMovil*' -ErrorAction SilentlyContinue; foreach ($p in 'TCP','UDP') { New-NetFirewallRule -Name ('NimboMovil' + $p) -DisplayName ('Nimbo movil ' + $p) -Direction Inbound -Action Allow -Protocol $p -LocalPort 8800 -RemoteAddress LocalSubnet,100.64.0.0/10 -Profile Any | Out-Null }; ' Listo: Nimbo ya acepta tu movil.' } catch { ' No ha salido bien: ' + $_ }"
pause
