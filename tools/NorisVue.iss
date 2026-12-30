; NorisVue installer (Inno Setup 6). Built by build_installer.bat.
;
; Installs the app, downloads ffmpeg, turns on IIS, and asks about a desktop
; icon and starting with Windows. The app keeps itself up to date after that.
;
; /DTESTING makes a copy that needs no administrator rights and leaves Windows
; itself alone: no IIS, no start-with-Windows task.

#define AppExe "NorisVue.exe"
#define TaskName "NorisVue App"
#define FfmpegUrl "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"

[Setup]
#ifdef TESTING
AppId=NorisVueTesting
PrivilegesRequired=lowest
OutputBaseFilename=NorisVue-Setup-testing
#else
AppId={{6E0B4C1B-6C0D-4B0E-9C61-3C5C2A1F7D52}
PrivilegesRequired=admin
OutputBaseFilename=NorisVue-Setup
AppMutex=Global\NorisVueApp
#endif
AppName=NorisVue
AppVersion=1.0
AppVerName=NorisVue 1.0
AppPublisher=Noris Solutions Pvt. Ltd.
AppPublisherURL=https://norisvue.com
AppCopyright=© 2026 Noris Solutions Pvt. Ltd. All Rights Reserved.
VersionInfoVersion=1.0.0.0
DefaultDirName={autopf}\NorisVue
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=dist
SetupIconFile=noris.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName=NorisVue
WizardStyle=modern
; The app is already compressed.
Compression=lzma2/fast
SolidCompression=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"
Name: "autostart"; Description: "Start NorisVue when Windows starts (when you sign in)"

[InstallDelete]
; An update downloaded by an earlier copy; the app fetches it again if needed.
Type: filesandordirs; Name: "{app}\updates"

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\NorisVue"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\NorisVue"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
#ifndef TESTING
Filename: "{sys}\dism.exe"; Parameters: "/online /enable-feature /featurename:IIS-WebServerRole /featurename:IIS-WebServer /featurename:IIS-CommonHttpFeatures /featurename:IIS-StaticContent /featurename:IIS-ManagementConsole /all /norestart /quiet"; StatusMsg: "Turning on the Windows web server (IIS). This can take a few minutes..."; Flags: runhidden waituntilterminated; Check: IisMissing
#endif
Filename: "{app}\{#AppExe}"; Description: "Open NorisVue now"; Flags: postinstall nowait skipifsilent runascurrentuser

[UninstallRun]
#ifndef TESTING
Filename: "{sys}\schtasks.exe"; Parameters: "/delete /tn ""{#TaskName}"" /f"; Flags: runhidden; RunOnceId: "Autostart"
#endif

[UninstallDelete]
; {app}\ffmpeg stays: cameras set up on this PC go on streaming with it.
Type: filesandordirs; Name: "{app}\updates"
Type: files; Name: "{app}\NorisVue.old.exe"

[Code]
var
  DownloadPage: TDownloadWizardPage;
  FfmpegZip: String;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Downloading what NorisVue needs',
    'Setup is downloading ffmpeg, which plays, streams and records the cameras.', nil);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
end;

{ Only a copy in the app's own folder counts: cameras start before anyone
  signs in, and must not depend on one user's ffmpeg. }
function FfmpegMissing: Boolean;
begin
  Result := not FileExists(ExpandConstant('{app}\ffmpeg\bin\ffmpeg.exe'));
end;

function IisMissing: Boolean;
begin
  Result := not RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\W3SVC');
end;

procedure DownloadFfmpeg;
var
  Sum: AnsiString;
  Again: Boolean;
begin
  FfmpegZip := '';
  repeat
    Again := False;
    DownloadPage.Show;
    try
      try
        DownloadPage.Clear;
        DownloadPage.Add('{#FfmpegUrl}.sha256', 'ffmpeg.sha256', '');
        DownloadPage.Download;
        if not LoadStringFromFile(ExpandConstant('{tmp}\ffmpeg.sha256'), Sum) then
          RaiseException('The checksum could not be read.');
        Sum := Copy(Trim(String(Sum)), 1, 64);
        if Length(Sum) <> 64 then
          RaiseException('The checksum is not valid.');
        DownloadPage.Clear;
        DownloadPage.Add('{#FfmpegUrl}', 'ffmpeg.zip', String(Sum));
        DownloadPage.Download;
        FfmpegZip := ExpandConstant('{tmp}\ffmpeg.zip');
      except
        Log('ffmpeg download: ' + GetExceptionMessage);
        Again := SuppressibleMsgBox('ffmpeg could not be downloaded:' + #13#10 +
          GetExceptionMessage + #13#10#13#10 +
          'Check the internet connection and choose Retry, or choose Cancel to go on ' +
          'without it. NorisVue can install it later.',
          mbError, MB_RETRYCANCEL, IDCANCEL) = IDRETRY;
      end;
    finally
      DownloadPage.Hide;
    end;
  until not Again;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and FfmpegMissing then
    DownloadFfmpeg;
end;

procedure UnpackFfmpeg;
var
  Dir: String;
  Code: Integer;
begin
  Dir := ExpandConstant('{app}\ffmpeg');
  WizardForm.StatusLabel.Caption := 'Installing ffmpeg...';
  ForceDirectories(Dir);
  if not Exec(ExpandConstant('{sys}\tar.exe'), '-xf "' + FfmpegZip + '" -C "' + Dir +
      '" --strip-components=1 "*/bin/ffmpeg.exe" "*/LICENSE"',
      '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) or FfmpegMissing then
  begin
    { No half-written ffmpeg.exe, or it would be taken for a good one. }
    DelTree(Dir, True, True, True);
    SuppressibleMsgBox('ffmpeg could not be installed. NorisVue will offer to install it.',
      mbError, MB_OK, IDOK);
  end;
end;

{ An app that needs administrator rights is not started from the Startup
  folder, so a task does it, for whoever signs in. The defaults would stop it
  on battery and after three days. }
procedure SetAutostart;
var
  Exe, Cmd: String;
  Code: Integer;
begin
  if WizardIsTaskSelected('autostart') then
  begin
    Exe := ExpandConstant('{app}\{#AppExe}');
    StringChangeEx(Exe, '''', '''''', True);
    Cmd := '$ErrorActionPreference=''Stop''; Register-ScheduledTask -Force -TaskName ''{#TaskName}''' +
      ' -Action (New-ScheduledTaskAction -Execute ''' + Exe + ''')' +
      ' -Trigger (New-ScheduledTaskTrigger -AtLogOn)' +
      ' -Principal (New-ScheduledTaskPrincipal -GroupId ''S-1-5-32-545'' -RunLevel Highest)' +
      ' -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries' +
      ' -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -Priority 5)';
    if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
        '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "' + Cmd + '"',
        '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      SuppressibleMsgBox('NorisVue could not be set to start with Windows.',
        mbError, MB_OK, IDOK);
  end
  else
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/delete /tn "{#TaskName}" /f',
      '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if FfmpegZip <> '' then
      UnpackFfmpeg;
#ifndef TESTING
    SetAutostart;
#endif
  end;
end;
