; DEVFACTORY Installer Script
; Per-user installation to %LOCALAPPDATA%\Programs\DEVFACTORY
; Data stored in %LOCALAPPDATA%\DEVFACTORY

#define AppName "DEVFACTORY"
#define AppVersion "0.1.0"
#define AppPublisher "DEVFACTORY"
#define AppExeName "DEVFACTORY.exe"
#define AppPublisherURL ""
#define AppSupportURL ""

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=DEVFACTORY-Setup
Compression=lzma2
SolidCompression=yes
; Per-user installation, no admin required
PrivilegesRequired=lowest
; Don't create uninstaller if installation fails
UninstallableIfNotSilent=yes
; Show license and components pages
WizardStyle=modern
ShowLanguageDialog=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Additional icons:"

[Files]
; Launcher executable
Source: "stage\DEVFACTORY\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
; Runtime - Python
Source: "stage\runtime\python\*"; DestDir: "{app}\runtime\python"; Flags: ignoreversion recursesubdirs createallsubdirs
; Runtime - Git
Source: "stage\runtime\git\*"; DestDir: "{app}\runtime\git"; Flags: ignoreversion recursesubdirs createallsubdirs
; Runtime - uv
Source: "stage\runtime\uv\*"; DestDir: "{app}\runtime\uv"; Flags: ignoreversion recursesubdirs createallsubdirs
; Runtime - venv with devfactory
Source: "stage\runtime\venv\*"; DestDir: "{app}\runtime\venv"; Flags: ignoreversion recursesubdirs createallsubdirs
; Application files
Source: "stage\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
; Run the launcher after installation (optional)
; Filename: "{app}\{#AppExeName}"; Description: "Launch DEVFACTORY"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Don't delete data directory by default
; Type: filesandordirs; Name: "{localappdata}\{#AppName}"

[Code]
function InitializeSetup(): Boolean;
var
  ResultCode: Integer;
begin
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DeleteData: Integer;
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\{#AppName}');
    if DirExists(DataDir) then
    begin
      if MsgBox('Do you want to delete your data (tasks, evidence, settings)?' + #13#10 +
                'This will delete: ' + DataDir, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
