[Setup]
AppId=MaenishCloudAssistant
AppName=Maenish Cloud Assistant
AppVersion=0.2.0-preview.10
DefaultDirName={localappdata}\Programs\MaenishCloud
PrivilegesRequired=lowest
OutputDir=out
OutputBaseFilename=Maenish-0.2.0-preview.10-Setup
UninstallDisplayIcon={app}\Assistant.exe
[Files]
Source: "Assistant.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{userprograms}\Maenish Cloud Assistant"; Filename: "{app}\Assistant.exe"
Name: "{userdesktop}\Maenish Cloud Assistant"; Filename: "{app}\Assistant.exe"
