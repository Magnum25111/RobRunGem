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

[Icons]
Name: "{group}\Rob Run Gem"; Filename: "{app}\RobRunGem.exe"
Name: "{group}\Rob Run Gem - Menu"; Filename: "{app}\RobRunGem.exe"; Parameters: "--menu"
Name: "{group}\Luk Rob Run Gem"; Filename: "{app}\RobRunGem.exe"; Parameters: "--stop"
Name: "{userdesktop}\Rob Run Gem"; Filename: "{app}\RobRunGem.exe"; Tasks: desktopicon
Name: "{userdesktop}\Rob Run Gem - Menu"; Filename: "{app}\RobRunGem.exe"; Parameters: "--menu"; Tasks: desktopicon

[Run]
Filename: "{app}\RobRunGem.exe"; Description: "Start Rob Run Gem nu"; Flags: nowait postinstall

[UninstallRun]
Filename: "{app}\RobRunGem.exe"; Parameters: "--stop"; Flags: runhidden; RunOnceId: "StopApp"
