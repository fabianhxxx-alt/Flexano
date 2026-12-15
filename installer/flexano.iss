; Flexano-Setup.exe für Windows bauen (Inno Setup 6):
;   iscc /DMyVersion=1.6.0 installer\flexano.iss
; Ergebnis: installer\Output\Flexano-Setup-<Version>.exe
;
; Installiert nur für den aktuellen Benutzer (keine Admin-Rechte) nach %LOCALAPPDATA%\Flexano\app,
; richtet über install.ps1 Python (falls nötig), die Pakete, den Befehl „flexano“ und die Symbole ein
; und startet Flexano. Deine Daten liegen getrennt in %USERPROFILE%\.flexano und bleiben beim Deinstallieren erhalten.

#ifndef MyVersion
  #define MyVersion "0.0.0"
#endif

[Setup]
AppId={{70E8D932-2343-4EAC-B8A5-68075011F62A}
AppName=Flexano
AppVersion={#MyVersion}
AppVerName=Flexano {#MyVersion}
AppPublisher=Flexano
AppPublisherURL=https://github.com/fabianhxxx-alt/Flexano
DefaultDirName={localappdata}\Flexano\app
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=Flexano-Setup-{#MyVersion}
SetupIconFile=..\flexano\web\brand\flexano.ico
UninstallDisplayIcon={app}\flexano\web\brand\flexano.ico
UninstallDisplayName=Flexano
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible arm64
CloseApplications=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
de.Installing=Flexano wird eingerichtet (Python, Pakete, Symbole) – beim ersten Mal ein paar Minuten …
en.Installing=Setting up Flexano (Python, packages, shortcuts) – takes a few minutes the first time …
de.SetupFailed=Die Einrichtung ist nicht vollständig gelungen (z. B. keine Internetverbindung).%n%nDas Protokoll liegt unter %TEMP%\flexano-install.log. Starte das Setup einfach noch einmal.
en.SetupFailed=Setup did not complete (e.g. no internet connection).%n%nThe log is at %TEMP%\flexano-install.log. Simply run the setup again.
de.StartNow=Flexano jetzt starten
en.StartNow=Start Flexano now

[Files]
Source: "..\flexano\*"; DestDir: "{app}\flexano"; Flags: recursesubdirs ignoreversion; Excludes: "__pycache__\*,*.pyc"
Source: "..\tools\*"; DestDir: "{app}\tools"; Flags: recursesubdirs ignoreversion; Excludes: "__pycache__\*,*.pyc"
Source: "..\docs\*.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\constraints.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\pyproject.toml"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\SECURITY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Run]
Filename: "{userdesktop}\Flexano.lnk"; Description: "{cm:StartNow}"; Flags: postinstall shellexec nowait skipifsilent

[UninstallRun]
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: "-X utf8 -m flexano stop"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "FlexanoStop"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\Flexano\bin"
Type: files; Name: "{userdesktop}\Flexano.lnk"
Type: files; Name: "{userprograms}\Flexano.lnk"

[Code]
// Einrichtung (Python, Pakete, Symbole) nach dem Kopieren – mit Fortschrittsfenster und klarer Meldung bei Fehlern
procedure CurStepChanged(CurStep: TSetupStep);
var
  R: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('Installing');
    if (not Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\install.ps1') + '" -NoSetup',
                 ExpandConstant('{app}'), SW_SHOWMINNOACTIVE, ewWaitUntilTerminated, R)) or (R <> 0) then
      SuppressibleMsgBox(CustomMessage('SetupFailed'), mbError, MB_OK, IDOK);
  end;
end;
