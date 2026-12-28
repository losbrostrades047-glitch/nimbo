# Prepara Nimbo en esta carpeta: entorno de Python, librerías y voz. No necesita administrador.
# Sets up Nimbo in this folder: Python environment, libraries and voice. No administrator rights needed.
param([string]$Idioma)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location -LiteralPath $PSScriptRoot
$idiomas = 'es', 'en', 'fr', 'pt', 'de', 'it'
if ($idiomas -notcontains $Idioma) {
    $suyo = (Get-UICulture).TwoLetterISOLanguageName
    if ($idiomas -notcontains $suyo) { $suyo = 'en' }
    Write-Host "`n  Language / Idioma:  es Español   en English   fr Français   pt Português   de Deutsch   it Italiano"
    $Idioma = (Read-Host "  [$suyo]").Trim().ToLower()
    if ($idiomas -notcontains $Idioma) { $Idioma = $suyo }
}
function T($es, $en) { if ($Idioma -eq 'es') { $es } else { $en } }
function Stop-Aviso($es, $en) { Write-Host "`n  $(T $es $en)" -ForegroundColor Yellow; exit 1 }

$python = '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $orden = $null
    foreach ($v in '3.13', '3.12') {
        try { & py "-$v" -c 'import sys; sys.exit(sys.maxsize < 2**32)' 2>$null; if ($LASTEXITCODE -eq 0) { $orden = $v; break } } catch { }
    }
    if (-not $orden) {
        Stop-Aviso 'Falta Python 3.13 de 64 bits. Descárgalo de https://www.python.org/downloads/windows/ y vuelve a abrir este archivo.' 'Python 3.13 (64-bit) is missing. Get it from https://www.python.org/downloads/windows/ and open this file again.'
    }
    Write-Host "  1/3  $(T 'Preparo Python...' 'Preparing Python...')"
    & py "-$orden" -m venv .venv
    if ($LASTEXITCODE) { Stop-Aviso 'No se ha podido preparar Python.' 'Python could not be prepared.' }
}
Write-Host "  2/3  $(T 'Instalo las librerías...' 'Installing the libraries...')"
& $python -m pip install --disable-pip-version-check --quiet --only-binary :all: -r requirements.txt
if ($LASTEXITCODE) { Stop-Aviso 'No se han podido instalar las librerías. Comprueba la conexión.' 'The libraries could not be installed. Check your connection.' }

# Los demás idiomas hablan con las voces de Windows y Chrome
$voces = @{
    es = 'es/es_ES/davefx/medium/es_ES-davefx-medium.onnx', 'd2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07'
    en = 'en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx', '41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb'
}
if ($voces.ContainsKey($Idioma)) {
    $ruta, $huella = $voces[$Idioma]
    $voz = 'voces\' + ($ruta -split '/')[-1]
    function Test-Voz($f) { (Test-Path $f) -and (Get-FileHash $f -Algorithm SHA256).Hash -eq $huella }
    Write-Host "  3/3  $(T 'Preparo la voz (63 MB)...' 'Preparing the voice (63 MB)...')"
    if (-not (Test-Voz $voz)) {
        [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
        try { Invoke-WebRequest -UseBasicParsing "https://huggingface.co/rhasspy/piper-voices/resolve/main/$ruta" -OutFile "$voz.parte" }
        catch { Stop-Aviso 'No se ha podido descargar la voz. Comprueba la conexión y vuelve a intentarlo.' 'The voice could not be downloaded. Check your connection and try again.' }
        if (-not (Test-Voz "$voz.parte")) { Remove-Item "$voz.parte"; Stop-Aviso 'La voz descargada no es la esperada y no se ha instalado.' 'The downloaded voice is not the expected one, so it was not installed.' }
        Move-Item -Force "$voz.parte" $voz
    }
}
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& $python -X utf8 -c "import json, sys, pathlib; p = pathlib.Path('.ajustes.json'); d = json.loads(p.read_text('utf-8')) if p.exists() else {}; d['idioma'] = sys.argv[1]; p.write_text(json.dumps(d, ensure_ascii=False), 'utf-8')" $Idioma
if ($LASTEXITCODE) { Stop-Aviso 'No se ha podido guardar el idioma.' 'The language could not be saved.' }

$acceso = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Nimbo.lnk'))
$acceso.TargetPath = "$PSScriptRoot\.venv\Scripts\pythonw.exe"
$acceso.Arguments = "`"$PSScriptRoot\escucha\clap_launcher.py`" --abrir"
$acceso.WorkingDirectory = $PSScriptRoot
$acceso.IconLocation = "$PSScriptRoot\nimbo.ico"
$acceso.Save()
Write-Host "`n  $(T 'Listo. Abre Nimbo desde el escritorio: la primera vez te pregunta lo que falta.' 'Done. Open Nimbo from the desktop: the first time it asks for whatever is missing.')" -ForegroundColor Green
