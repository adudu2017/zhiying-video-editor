#ifndef Payload
  #error Payload is required
#endif
#ifndef Output
  #error Output is required
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
[Setup]
AppId={{7D4B4A4C-579F-48EF-9573-D06CE2856C7C}
AppName=知映剪辑服务
AppVersion={#AppVersion}
AppPublisher=知映
VersionInfoDescription=知映剪辑服务安装程序
VersionInfoProductName=知映剪辑服务
DefaultDirName={code:DefaultInstallPath}
DefaultGroupName=Zhiying
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=no
OutputDir={#Output}
OutputBaseFilename=zhiying-companion-setup
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=知映剪辑服务
UninstallDisplayIcon={app}\runtime\pythonw.exe
CloseApplications=no
SetupLogging=yes

[Languages]
Name: chinesesimplified; MessagesFile: "languages\ChineseSimplified.isl"

[Tasks]
Name: autostart; Description: "登录 Windows 后自动启动知映剪辑服务（推荐）"; Flags: checkedonce

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\知映剪辑服务"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\companion\launch.py"""; WorkingDir: "{app}"
Name: "{group}\卸载知映剪辑服务"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Zhiying\Companion"; ValueType: string; ValueName: "DataDir"; ValueData: "{code:SelectedDataPath}"
Root: HKCU; Subkey: "Software\Zhiying\Companion"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ZhiyingCompanion"; ValueData: """{app}\runtime\pythonw.exe"" ""{app}\companion\launch.py"" --background"; Flags: uninsdeletevalue; Tasks: autostart
Root: HKCU; Subkey: "Software\Classes\zhiying-assistant"; ValueType: string; ValueData: "URL:Zhiying Assistant"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\zhiying-assistant"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\zhiying-assistant\shell\open\command"; ValueType: string; ValueData: """{app}\runtime\pythonw.exe"" ""{app}\companion\launch.py"" ""%1"""

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\companion\launch.py"""; Description: "启动知映剪辑服务"; Flags: postinstall nowait skipifsilent

[Code]
var DataPage: TInputDirWizardPage;

function DefaultInstallPath(Param: String): String;
begin
  if DirExists('D:\') then Result := 'D:\Zhiying\' + GetUserNameString() + '\application'
  else Result := ExpandConstant('{localappdata}\ZhiyingCompanion\application');
end;

function SelectedDataPath(Param: String): String;
begin
  if DataPage.Values[0] = '' then DataPage.Values[0] := ExpandConstant('{app}\workspace');
  Result := DataPage.Values[0];
end;

procedure InitializeWizard();
var Previous: String;
begin
  DataPage := CreateInputDirPage(wpSelectDir, '选择素材工作区', '设置素材、草稿与成片的保存位置', '可选择 D 盘或其他磁盘。升级时建议保留原工作区；已有文件不会自动移动。', False, '');
  DataPage.Add('素材工作区：');
  if RegQueryStringValue(HKCU, 'Software\Zhiying\Companion', 'DataDir', Previous) then DataPage.Values[0] := Previous
  else if DirExists(ExpandConstant('{localappdata}\ZhiyingCompanion\data')) or FileExists(ExpandConstant('{localappdata}\ZhiyingCompanion\settings.json')) then DataPage.Values[0] := ExpandConstant('{localappdata}\ZhiyingCompanion')
  else DataPage.Values[0] := '';
  if ExpandConstant('{param:WORKSPACE|}') <> '' then DataPage.Values[0] := ExpandConstant('{param:WORKSPACE|}');
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = DataPage.ID) and (DataPage.Values[0] = '') then DataPage.Values[0] := ExpandConstant('{app}\workspace');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    if DataPage.Values[0] = '' then DataPage.Values[0] := ExpandConstant('{app}\workspace');
    SaveStringToFile(ExpandConstant('{app}\workspace-path.txt'), DataPage.Values[0], False);
  end;
end;

function StopAssistant(): Boolean;
var ResultCode: Integer; Py, Previous, Launcher: String;
begin
  Result := True;
  Py := ExpandConstant('{app}\runtime\python.exe');
  Launcher := ExpandConstant('{app}\companion\launch.py');
  if not FileExists(Py) then begin
    if not RegQueryStringValue(HKCU, 'Software\Zhiying\Companion', 'InstallDir', Previous) then Previous := ExpandConstant('{localappdata}\ZhiyingCompanion\application');
    Py := Previous + '\runtime\python.exe'; Launcher := Previous + '\companion\launch.py';
  end;
  if FileExists(Py) then
    Result := Exec(Py, '"' + Launcher + '" --stop-if-idle', ExtractFileDir(Py), SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not StopAssistant() then
    Result := '当前有任务正在执行，请完成或取消后再重试安装。已有文件尚未被替换。';
end;

function InitializeUninstall(): Boolean;
begin
  Result := StopAssistant();
  if not Result then MsgBox('请先完成或取消当前任务，再卸载程序。素材与草稿将予以保留。', mbError, MB_OK);
end;
