; Inno Setup: laver RobRunGem-Setup.exe. Installerer uden administrator-rettigheder.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
[Setup]
AppId={{882D11A5-852E-4C1E-8B84-3B8F5399246F}
AppName=Rob Run Gem
AppVersion={#AppVersion}
AppPublisher=Magnus
DefaultDirName={localappdata}\Programs\RobRunGem
DefaultGroupName=Rob Run Gem
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=out
OutputBaseFilename=RobRunGem-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
UninstallDisplayName=Rob Run Gem

[Languages]
Name: "danish"; MessagesFile: "compiler:Languages\Danish.isl"

[Tasks]
Name: "desktopicon"; Description: "Genvej på skrivebordet"; GroupDescription: "Genveje:"

[Files]
Source: "..\dist\RobRunGem\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\bundled\*"; DestDir: "{app}\bundled"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\bundled"
; rester fra aeldre versioner (RobRunGem.exe lavet med PyInstaller)
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\RobRunGem.exe"

[Icons]
Name: "{group}\Rob Run Gem"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\robrun.ico"
Name: "{group}\Rob Run Gem - Menu"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"" --menu"; WorkingDir: "{app}"; IconFilename: "{app}\robrun.ico"
Name: "{group}\Luk Rob Run Gem"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"" --stop"; WorkingDir: "{app}"; IconFilename: "{app}\robrun.ico"
Name: "{userdesktop}\Rob Run Gem"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\robrun.ico"; Tasks: desktopicon
Name: "{userdesktop}\Rob Run Gem - Menu"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"" --menu"; WorkingDir: "{app}"; IconFilename: "{app}\robrun.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; Description: "Start Rob Run Gem nu"; Flags: nowait postinstall

[UninstallRun]
Filename: "{app}\pythonw.exe"; Parameters: """{app}\launcher.py"" --stop"; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
