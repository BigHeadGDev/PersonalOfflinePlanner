; Adapted from Project Planner 1.4.2 (MIT, see licenses/ProjectPlanner-MIT.txt).
#define Product "Personal Offline Planner"
#ifdef TestRoot
#define Key "BigHeadGDev.POP.Test." + TestId
#define Home TestRoot + "\Programs\POP"
#define Menu TestRoot + "\Menu"
#define Desk TestRoot + "\Desktop"
#else
#define Key "BigHeadGDev.PersonalOfflinePlanner"
#define Home "{localappdata}\Programs\POP"
#define Menu "{userprograms}"
#define Desk "{userdesktop}"
#endif
[Setup]
AppId={#Key}
AppName={#Product}
AppVersion={#Version}
AppPublisher=BigHeadGDev
AppPublisherURL=https://github.com/BigHeadGDev/PersonalOfflinePlanner
AppUpdatesURL=https://github.com/BigHeadGDev/PersonalOfflinePlanner/releases/latest
DefaultDirName={#Home}
DefaultGroupName=Personal Offline Planner
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
UsePreviousAppDir=yes
UsePreviousTasks=yes
DisableDirPage=no
AppendDefaultDirName=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
WizardStyle=modern
OutputDir={#Candidate}
OutputBaseFilename=POP-Setup-v{#Version}
SetupIconFile=..\assets\pop.ico
UninstallDisplayIcon={app}\POP.exe
VersionInfoVersion={#Version}.0
VersionInfoProductName=Personal Offline Planner
VersionInfoDescription=POP 설치 프로그램
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=no
RestartApplications=no
AppMutex=BigHeadGDev.POP.Running
SetupMutex=BigHeadGDev.POP.Setup
[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
[Messages]
SetupAppRunningError=POP가 실행 중입니다. 집중을 마치고 메모를 저장한 뒤 트레이의 POP 메뉴에서 완전 종료하세요.%n창을 닫아도 트레이에 남을 수 있습니다.
UninstallAppRunningError=먼저 집중을 마치고 입력을 저장한 뒤 트레이에서 POP를 완전 종료하세요.
WelcomeLabel1=Personal Offline Planner 설치
WelcomeLabel2=공부와 일상을 위한 오프라인 플래너 POP v{#Version}을 설치합니다.%n%n사용자 데이터는 설치 폴더와 분리해 보관합니다.%n%nWindows x64, WebView2 Evergreen 및 Visual C++ v14 x64 런타임이 필요합니다.
[Tasks]
Name: desktopicon; Description: "바탕 화면에 POP 바로가기 만들기"; Flags: unchecked
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "{#Manifest}"; DestDir: "{app}"; DestName: "owned.sha256"; Flags: ignoreversion
[Icons]
Name: "{#Menu}\Personal Offline Planner"; Filename: "{app}\POP.exe"; WorkingDir: "{app}"
Name: "{#Desk}\POP"; Filename: "{app}\POP.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\POP.exe"; Description: "POP 바로 실행"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent runasoriginaluser

[Code]
const
  RegKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Key}_is1';
var
  Mode, Previous, Location: String;
  OldFiles: TArrayOfString;

function InitializeSetup(): Boolean;
var
  Prev: String;
  A, B: Int64;
begin
  Mode := '설치';
  Result := True;
  if RegQueryStringValue(HKCU, RegKey, 'DisplayVersion', Prev) then begin
    Result := StrToVersion(Prev, A) and StrToVersion('{#Version}', B) and (ComparePackedVersion(A, B) <= 0);
    if Result then begin
      Previous := Prev;
      RegQueryStringValue(HKCU, RegKey, 'InstallLocation', Location);
      if ComparePackedVersion(A, B) = 0 then Mode := '복구 설치'
      else Mode := '업데이트';
    end;
    if not Result then
      SuppressibleMsgBox('설치된 버전(' + Prev + ')을 확인하세요. 이전 버전으로 덮어쓸 수 없습니다.', mbError, MB_OK, IDOK);
  end;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (Previous <> '') and ((PageID = wpWelcome) or
    (PageID = wpSelectDir) or (PageID = wpSelectProgramGroup) or (PageID = wpSelectTasks));
end;

procedure CurPageChanged(PageID: Integer);
var
  Title, Detail: String;
begin
  Title := 'POP ' + Mode;
  WizardForm.Caption := Title;
  if PageID = wpReady then begin
    WizardForm.PageNameLabel.Caption := Title + ' 준비';
    WizardForm.PageDescriptionLabel.Caption := '아래 내용을 확인한 후 [' + Mode + '] 버튼을 누르세요.';
    WizardForm.NextButton.Caption := Mode;
    if Previous <> '' then begin
      WizardForm.ReadyLabel.Caption := '기존 일정, 공부 기록, 설정 및 백업이 유지됩니다.';
      Detail := '현재 설치된 버전    v' + Previous + #13#10 +
        Mode + ' 대상 버전    v{#Version}' + #13#10#13#10 +
        '기존 설치 경로' + #13#10 + Location + #13#10#13#10 +
        '기존 바로가기 설정을 유지합니다.';
      WizardForm.ReadyMemo.Visible := True;
      WizardForm.ReadyMemo.Text := Detail;
    end;
  end else if PageID = wpInstalling then begin
    WizardForm.PageNameLabel.Caption := Mode + ' 중';
    WizardForm.PageDescriptionLabel.Caption := 'POP v{#Version} ' + Mode + ' 작업을 진행하고 있습니다.';
  end else if PageID = wpFinished then begin
    WizardForm.FinishedHeadingLabel.Caption := Title + ' 완료';
    WizardForm.FinishedLabel.Caption := 'POP v{#Version} ' + Mode + ' 작업을 완료했습니다.' + #13#10#13#10 + '바로 실행하려면 아래 항목을 선택하고 마침을 누르세요.';
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Prev, Dir, Data: String;
  Find: TFindRec;
begin
  if CheckForMutexes('BigHeadGDev.POP.Running') then begin
    Result := '메모와 집중 기록을 저장한 뒤 트레이에서 POP를 완전 종료하세요.';
    Exit;
  end;
  Dir := AddBackslash(ExpandFileName(ExpandConstant('{app}')));
  Data := ExpandConstant('{localappdata}\POP\');
  if (Length(Dir) <= 3) or (Copy(Dir, 1, 2) = '\\') then begin
    Result := '로컬 드라이브의 전용 하위 폴더를 선택하세요.';
    Exit;
  end;
  if (Pos(Lowercase(Data), Lowercase(Dir)) = 1) or (Pos(Lowercase(Dir), Lowercase(Data)) = 1) then begin
    Result := '사용자 데이터 폴더와 분리된 경로를 선택하세요.';
    Exit;
  end;
  if (Previous <> '') and (Location = '') then begin
    Result := '기존 설치 정보를 확인할 수 없습니다. 사용자 데이터를 보존하고 기존 앱을 먼저 제거하세요.';
    Exit;
  end;
  if RegQueryStringValue(HKCU, RegKey, 'InstallLocation', Prev) then begin
    if CompareText(AddBackslash(Prev), Dir) <> 0 then begin
      Result := '기존 설치 경로에서만 업데이트할 수 있습니다.';
      Exit;
    end;
    LoadStringsFromFile(Dir + 'owned.sha256', OldFiles);
  end else if FindFirst(Dir + '*', Find) then begin
    try
      repeat
        if (Find.Name <> '.') and (Find.Name <> '..') then begin
          Result := '처음 설치할 때는 기존 포터블 폴더 대신 빈 폴더를 선택하세요.';
          Exit;
        end;
      until not FindNext(Find);
    finally
      FindClose(Find);
    end;
  end;
end;

function GetFileAttributes(Name: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function SafeManagedPath(Rel: String): Boolean;
var
  Path: String;
begin
  Result := False;
  if (Pos('_internal\', Rel) <> 1) and (Pos('licenses\', Rel) <> 1) then Exit;
  if (Pos('..', Rel) > 0) or (Pos(':', Rel) > 0) or (Pos('/', Rel) > 0) then Exit;
  Path := ExpandConstant('{app}\') + Rel;
  while Length(Path) > Length(ExpandConstant('{app}')) do begin
    if (GetFileAttributes(Path) and $400) <> 0 then Exit;
    Path := ExtractFileDir(Path);
  end;
  Result := True;
end;

procedure CurStepChanged(Step: TSetupStep);
var
  Current: TStringList;
  I: Integer;
  Rel, Path: String;
begin
  if (Step <> ssPostInstall) or (GetArrayLength(OldFiles) = 0) then Exit;
  Current := TStringList.Create;
  try
    Current.LoadFromFile(ExpandConstant('{app}\owned.sha256'));
    for I := 0 to Current.Count - 1 do
      Current[I] := Copy(Current[I], 67, MaxInt);
    for I := 0 to GetArrayLength(OldFiles) - 1 do begin
      Rel := Copy(OldFiles[I], 67, MaxInt);
      if (Current.IndexOf(Rel) < 0) and SafeManagedPath(Rel) then begin
        Path := ExpandConstant('{app}\') + Rel;
        try
          if FileExists(Path) and (CompareText(GetSHA256OfFile(Path), Copy(OldFiles[I], 1, 64)) = 0) then
            DeleteFile(Path);
        except
          Log('Preserving unreadable previous file: ' + Rel);
        end;
      end;
    end;
  finally
    Current.Free;
  end;
end;


function InitializeUninstall(): Boolean;
begin
  Result := SuppressibleMsgBox('프로그램과 바로가기를 제거합니다. 일정, 메모, 설정과 백업은 다음 위치에 유지됩니다.' + #13#10 +
    ExpandConstant('{localappdata}\POP') + #13#10#13#10 +
    '기록까지 지우려면 제거 후 위 폴더를 별도로 삭제하세요. 계속하시겠습니까?', mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;
