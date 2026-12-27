#define Version GetEnv("JARVIS_VERSION")

[Setup]
AppId=com.toingg.jarvis
AppName=Toingg Jarvis
AppVersion={#Version}
AppPublisher=Toingg
DefaultDirName={localappdata}\Programs\Toingg Jarvis
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=Jarvis-{#Version}-windows-x64
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Jarvis.exe

[Files]
Source: "..\dist\Jarvis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Toingg Jarvis"; Filename: "{app}\Jarvis.exe"; WorkingDir: "{app}"
