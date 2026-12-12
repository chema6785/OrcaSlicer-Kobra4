; Spoolman for Windows, packed for Kobra 4 Server users (no Docker, no Home Assistant).
; Spoolman: https://github.com/Donkie/Spoolman (MIT). Build: iscc /DAppVersion=0.27.1 /DSrc=dist\Spoolman spoolman.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Src
  #define Src "dist\Spoolman"
#endif

[Setup]
AppId={{6F2B8C1E-3D47-4A5B-9C2E-7A1D4E8F0B35}
AppName=Spoolman
AppVersion={#AppVersion}
AppVerName=Spoolman {#AppVersion}
AppPublisher=Donkie/Spoolman (empaquetado para Kobra 4 Server)
AppPublisherURL=https://github.com/chema6785/OrcaSlicer-Kobra4/wiki/Bobinas-y-Spoolman
DefaultDirName={userpf}\Spoolman
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=Spoolman-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile={#Src}\LICENSE-Spoolman.txt
UninstallDisplayName=Spoolman
UninstallDisplayIcon={app}\python\Spoolman.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "firewall"; Description: "Dejar que el móvil llegue a Spoolman en casa (abre el puerto 7912 en redes privadas; pide permiso de administrador)"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[INI]
Filename: "{app}\Abrir Spoolman.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:7912"

[Icons]
Name: "{userprograms}\Spoolman"; Filename: "{app}\Abrir Spoolman.url"; Comment: "Abre Spoolman en el navegador"
Name: "{userprograms}\Arrancar Spoolman"; Filename: "{app}\python\Spoolman.exe"; Parameters: """{app}\spoolman_launcher.pyw"""; WorkingDir: "{app}"
Name: "{userstartup}\Spoolman"; Filename: "{app}\python\Spoolman.exe"; Parameters: """{app}\spoolman_launcher.pyw"""; WorkingDir: "{app}"

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Spoolman"" dir=in action=allow protocol=TCP localport=7912 profile=private"; Flags: runhidden shellexec waituntilterminated; Verb: runas; Tasks: firewall; StatusMsg: "Abriendo el puerto 7912…"
Filename: "{app}\python\Spoolman.exe"; Parameters: """{app}\spoolman_launcher.pyw"""; WorkingDir: "{app}"; Flags: nowait; StatusMsg: "Arrancando Spoolman…"
Filename: "{app}\Abrir Spoolman.url"; Description: "Abrir Spoolman en el navegador (tarda unos segundos la primera vez)"; Flags: postinstall shellexec nowait skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Spoolman.exe"; Flags: runhidden; RunOnceId: "StopSpoolman"

[UninstallDelete]
Type: files; Name: "{app}\Abrir Spoolman.url"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Messages]
es.FinishedLabel=Spoolman está instalado y arranca solo con Windows. Tus bobinas se guardan aparte (AppData\Local\Spoolman) y se conservan si lo desinstalas.%n%nEn Kobra 4 Server no hay que hacer nada: lo encuentra solo en http://localhost:7912.

[Code]
procedure StopSpoolman();
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Spoolman.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(800);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopSpoolman();
  Result := '';
end;
