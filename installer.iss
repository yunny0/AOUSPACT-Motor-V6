; -----------------------------------------------------------------------------
; AOUSPACT Motor V1 Controller — Inno Setup 安装包脚本
; 依赖: Inno Setup 6  https://jrsoftware.org/isinfo.php
; 用法: iscc installer.iss
;       或双击 build.bat（自动调用）
; -----------------------------------------------------------------------------

#define AppName      "AOUSPACT Motor Controller"
#define AppVersion   "1.0.0"
#define AppPublisher "AOUSPACT"
#define AppExeName   "AOUSPACT_Motor.exe"
#define SrcDir       "dist"

[Setup]
AppId={{A0U5PACT-M0T0R-V001-FPGA-C0NTR0LLER}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=no
OutputDir=installer_output
OutputBaseFilename=AOUSPACT_Motor_Setup_v{#AppVersion}
SetupIconFile=
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=6.1

; 安装后自动启动
[Run]
Filename: "{app}\{#AppExeName}"; Description: "立即启动 AOUSPACT Motor Controller"; Flags: nowait postinstall skipifsilent

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标:"; Flags: unchecked
Name: "startmenuicon"; Description: "创建开始菜单快捷方式"; GroupDescription: "附加图标:"

[Files]
; 主程序
Source: "{#SrcDir}\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}";    Filename: "{app}\{#AppExeName}"
Name: "{group}\卸载";          Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
// 检查 NI-RIO 驱动是否已安装（仅提示，不阻止安装）
function NiRioInstalled(): Boolean;
var
  S: String;
begin
  Result := RegQueryStringValue(HKLM,
    'SOFTWARE\National Instruments\NI-RIO',
    'Version', S);
  if not Result then
    Result := RegQueryStringValue(HKLM,
      'SOFTWARE\WOW6432Node\National Instruments\NI-RIO',
      'Version', S);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not NiRioInstalled() then
      MsgBox(
        '提示: 未检测到 NI-RIO 驱动。' + #13#10 +
        '如需连接真实 FPGA 硬件，请安装:' + #13#10 +
        '  NI-RIO（含 NI-RIO 驱动和 FPGA 模块）' + #13#10 +
        '下载地址: ni.com/downloads' + #13#10#13#10 +
        '无硬件时可使用 Mock 模式启动（命令行加 --mock 参数）。',
        mbInformation, MB_OK);
  end;
end;
