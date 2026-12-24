[Setup]
AppId=PG-AGI.ToinggJarvis
AppName=Toingg Jarvis
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\ToinggJarvis
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=Jarvis-{#Version}-windows-x64
UninstallDisplayIcon={app}\Jarvis.exe
[Files]
Source: "..\dist\Jarvis\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{userprograms}\Toingg Jarvis"; Filename: "{app}\Jarvis.exe"
