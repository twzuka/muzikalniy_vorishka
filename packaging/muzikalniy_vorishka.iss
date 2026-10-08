#define AppName "muzikalniy_vorishka"
#ifndef AppVersion
  #define AppVersion "0.1.2"
#endif
#define AppPublisher "twzuka"
#define AppExeName "muzikalniy_vorishka-gui.exe"

[Setup]
AppId={{A0F2A16B-7C85-4E03-BE7A-1ACAE10B7C01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\dist\installer
OutputBaseFilename={#AppName}-setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppExeName}

[Files]
Source: "..\dist\muzikalniy_vorishka-gui\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\dist\muzikalniy_vorishka\*"; DestDir: "{app}\cli"; Flags: recursesubdirs ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
Name: "{autoprograms}\{#AppName} (CLI)"; Filename: "{app}\cli\muzikalniy_vorishka.exe"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Запустить {#AppName}"; Flags: nowait postinstall skipifsilent
