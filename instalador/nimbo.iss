; Instalador de Nimbo para Windows. Se fabrica con instalador\crear.py
[Setup]
AppId={{6B0C2F4E-3C1D-4B7A-9E55-4E696D626F01}
AppName=Nimbo
AppVersion=1.0
AppPublisher=Nimbo
AppPublisherURL=https://github.com/losbrostrades047-glitch/nimbo-voice-assistant
DefaultDirName={localappdata}\Programs\Nimbo
PrivilegesRequired=lowest
#ifndef Corto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
MinVersion=10.0
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
#ifdef Corto
OutputBaseFilename=Nimbo-Setup-32bits
#else
OutputBaseFilename=Nimbo-Setup-64bits
#endif
SetupIconFile={#Obra}\nimbo.ico
UninstallDisplayIcon={app}\nimbo.ico
UninstallDisplayName=Nimbo
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
ShowLanguageDialog=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
es.Palmadas=Despertar a Nimbo con dos palmadas (escucha desde que inicias Windows)
en.Palmadas=Wake Nimbo with two claps (listens from when Windows starts)
fr.Palmadas=Réveiller Nimbo en tapant deux fois dans les mains (écoute dès le démarrage de Windows)
pt.Palmadas=Acordar o Nimbo com duas palmas (ouve desde que o Windows inicia)
de.Palmadas=Nimbo mit zweimal Klatschen wecken (hört ab dem Windows-Start zu)
it.Palmadas=Svegliare Nimbo con due battiti di mani (ascolta dall'avvio di Windows)
es.Chrome=Nimbo necesita Google Chrome y no está en este equipo.%n%n¿Lo descargo de Google y lo instalo?
en.Chrome=Nimbo needs Google Chrome, which is not on this computer.%n%nDownload it from Google and install it?
fr.Chrome=Nimbo a besoin de Google Chrome, absent de cet ordinateur.%n%nLe télécharger depuis Google et l'installer ?
pt.Chrome=O Nimbo precisa do Google Chrome, que não está neste computador.%n%nTransferi-lo da Google e instalá-lo?
de.Chrome=Nimbo braucht Google Chrome, das auf diesem Computer fehlt.%n%nVon Google herunterladen und installieren?
it.Chrome=Nimbo ha bisogno di Google Chrome, assente su questo computer.%n%nScaricarlo da Google e installarlo?
es.Descarga=No se ha podido descargar un componente. Comprueba la conexión y vuelve a intentarlo.
en.Descarga=A component could not be downloaded. Check your connection and try again.
fr.Descarga=Un composant n'a pas pu être téléchargé. Vérifiez la connexion et réessayez.
pt.Descarga=Não foi possível transferir um componente. Verifique a ligação e tente de novo.
de.Descarga=Eine Komponente konnte nicht geladen werden. Verbindung prüfen und erneut versuchen.
it.Descarga=Impossibile scaricare un componente. Controlla la connessione e riprova.
es.Borrar=¿Borrar también tus ajustes, listas y recordatorios de Nimbo?
en.Borrar=Also delete your Nimbo settings, lists and reminders?
fr.Borrar=Supprimer aussi vos réglages, listes et rappels de Nimbo ?
pt.Borrar=Apagar também as suas definições, listas e lembretes do Nimbo?
de.Borrar=Auch deine Einstellungen, Listen und Erinnerungen von Nimbo löschen?
it.Borrar=Eliminare anche impostazioni, liste e promemoria di Nimbo?

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"
Name: "palmadas"; Description: "{cm:Palmadas}"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\.venv"

[Files]
Source: "{#Obra}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "{#Obra}\.env.example"; DestDir: "{app}"; DestName: ".env"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{userprograms}\Nimbo"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\escucha\clap_launcher.py"" --abrir"; WorkingDir: "{app}"; IconFilename: "{app}\nimbo.ico"
Name: "{userdesktop}\Nimbo"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\escucha\clap_launcher.py"" --abrir"; WorkingDir: "{app}"; IconFilename: "{app}\nimbo.ico"; Tasks: escritorio
Name: "{userstartup}\Nimbo Palmadas"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\escucha\clap_launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\nimbo.ico"; Tasks: palmadas

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\escucha\clap_launcher.py"""; WorkingDir: "{app}"; Flags: nowait skipifsilent; Tasks: palmadas
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\escucha\clap_launcher.py"" --abrir"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,Nimbo}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\escucha\__pycache__"
Type: files; Name: "{userstartup}\Nimbo Palmadas.lnk"

[Code]
var
  Descargas: TDownloadWizardPage;
  PonerChrome, PonerVC: Boolean;

{ Cierra solo lo que se ejecuta desde la carpeta de Nimbo. Get-Process no sirve: este PowerShell puede ser de 32 bits }
procedure CerrarNimbo;
var
  Carpeta: String;
  Codigo: Integer;
begin
  Carpeta := ExpandConstant('{app}');
  StringChangeEx(Carpeta, '''', '''''', True);
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -Command "$c = ''' + Carpeta + '\''; Get-CimInstance Win32_Process | Where-Object { $_.Name -like ''python*'' -and $_.ExecutablePath -and $_.ExecutablePath.StartsWith($c, ''OrdinalIgnoreCase'') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; Start-Sleep -Milliseconds 700"',
    '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

function HayChrome: Boolean;
begin
  Result := (IsWin64 and FileExists(ExpandConstant('{commonpf64}\Google\Chrome\Application\chrome.exe'))) or
    FileExists(ExpandConstant('{commonpf32}\Google\Chrome\Application\chrome.exe')) or
    FileExists(ExpandConstant('{localappdata}\Google\Chrome\Application\chrome.exe'));
end;

procedure InitializeWizard;
begin
  Descargas := CreateDownloadPage(SetupMessage(msgWizardPreparing), SetupMessage(msgPreparingDesc), nil);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  CerrarNimbo;
  { La voz necesita las librerías de Visual C++; casi todos los equipos ya las tienen }
#ifdef Corto
  PonerVC := False;
#else
  PonerVC := not FileExists(ExpandConstant('{sys}\msvcp140.dll')) or not FileExists(ExpandConstant('{sys}\msvcp140_1.dll'));
#endif
  PonerChrome := not HayChrome and (SuppressibleMsgBox(CustomMessage('Chrome'), mbConfirmation, MB_YESNO, IDNO) = IDYES);
  if PonerVC or PonerChrome then
  begin
    Descargas.Clear;
    if PonerVC then
      Descargas.Add('https://aka.ms/vs/17/release/vc_redist.x64.exe', 'vc_redist.x64.exe', '');
    if PonerChrome then
      Descargas.Add('https://dl.google.com/chrome/install/latest/chrome_installer.exe', 'chrome_installer.exe', '');
    Descargas.Show;
    try
      try
        Descargas.Download;
      except
        Result := CustomMessage('Descarga');
      end;
    finally
      Descargas.Hide;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Codigo: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  if PonerVC then
    ShellExec('', ExpandConstant('{tmp}\vc_redist.x64.exe'), '/install /quiet /norestart', '', SW_SHOW, ewWaitUntilTerminated, Codigo);
  if PonerChrome then
    ShellExec('', ExpandConstant('{tmp}\chrome_installer.exe'), '', '', SW_SHOW, ewWaitUntilTerminated, Codigo);
  if not FileExists(ExpandConstant('{app}\.ajustes.json')) then
    SaveStringToFile(ExpandConstant('{app}\.ajustes.json'), '{"idioma": "' + ActiveLanguage + '"}', False);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    CerrarNimbo;
  if (CurUninstallStep = usPostUninstall) and
    (SuppressibleMsgBox(CustomMessage('Borrar'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
    DelTree(ExpandConstant('{app}'), True, True, True);
end;
