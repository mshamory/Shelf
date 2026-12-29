; Inno Setup: Shelf-Setup-<version>.exe, from what PyInstaller put in dist\Shelf.
; build.ps1 passes AppVersion ("0.4.0", as shown), NumericVersion ("0.4.0.0") and IconFile.

[Setup]
AppId={{7D2B7C52-9C0E-4E0B-8F5B-5B1D4A6C3E21}
AppName=Shelf
AppVersion={#AppVersion}
AppPublisher=Mike Shamory
AppPublisherURL=https://github.com/mshamory/Shelf
AppSupportURL=https://github.com/mshamory/Shelf/issues
VersionInfoVersion={#NumericVersion}
; For this Windows user only, so no administrator password.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Shelf
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Shelf.exe
SourceDir=..
OutputDir=dist
OutputBaseFilename=Shelf-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: desktopicon; Description: "Put a Shelf icon on the desktop"; Flags: unchecked
; Only the first time: later, the menu of Shelf's icon has the say.
Name: startup; Description: "Start Shelf when I sign in"; Flags: unchecked; Check: IsFirstInstall

[InstallDelete]
; Files the new version no longer has.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Shelf\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Shelf"; Filename: "{app}\Shelf.exe"
Name: "{autodesktop}\Shelf"; Filename: "{app}\Shelf.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Shelf"; ValueData: """{app}\Shelf.exe"" --background"; Tasks: startup

[Run]
Filename: "{app}\Shelf.exe"; Description: "Open Shelf"; Flags: postinstall nowait skipifsilent

[Code]
function IsFirstInstall: Boolean;
begin
  Result := not RegKeyExists(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7D2B7C52-9C0E-4E0B-8F5B-5B1D4A6C3E21}_is1');
end;

// Whether Shelf.exe can be replaced: it can't until its process has quite ended.
function WaitUntilFree(FileName: String): Boolean;
var
  I: Integer;
  Stream: TFileStream;
begin
  Result := False;
  for I := 1 to 75 do
  begin
    try
      Stream := TFileStream.Create(FileName, fmOpenReadWrite or fmShareExclusive);
      Stream.Free;
      Result := True;
    except
      Sleep(200);
    end;
    if Result then
      Exit;
  end;
end;

function StopShelf: Boolean;
var
  Code: Integer;
begin
  Result := True;
  if FileExists(ExpandConstant('{app}\Shelf.exe')) then
    Result := Exec(ExpandConstant('{app}\Shelf.exe'), '--quit', '', SW_HIDE,
      ewWaitUntilTerminated, Code) and (Code = 0)
      and WaitUntilFree(ExpandConstant('{app}\Shelf.exe'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not StopShelf then
    Result := 'Shelf is still running. Choose Quit in the menu of its icon next to the clock, then try again.';
end;

function InitializeUninstall: Boolean;
begin
  Result := StopShelf;
  if not Result then
    SuppressibleMsgBox('Shelf is still running. Choose Quit in the menu of its icon next to the clock, then try again.',
      mbError, MB_OK, IDOK);
end;

{ What Shelf keeps when it's removed, unless "Delete everything" is chosen. Only the folders it
  makes itself: others, set in .env, may hold files that aren't Shelf's. }
function LibraryFolder: String;
begin
  Result := GetEnv('USERPROFILE');
  if Result <> '' then
    Result := AddBackslash(Result) + 'Shelf Library';
end;

function DataFolder: String;
begin
  Result := ExpandConstant('{localappdata}\Shelf');
end;

var
  DeleteData: Boolean;

{ For uninstalling silently: unins000.exe /VERYSILENT /DELETEDATA }
function DeleteDataParam: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/DELETEDATA') = 0 then
      Result := True;
end;

function AskToDeleteData: Boolean;
var
  Folders, Others: String;
begin
  Folders := LibraryFolder + #13#10 + DataFolder;
  Others := '';
  if FileExists(DataFolder + '\.env') then
    Others := #13#10#13#10 + 'If you chose other folders in the .env file, those are left alone.';
  Result := False;
  { The first button is the default. }
  if TaskDialogMsgBox('Keep your books and reading progress?',
      'They are in these folders:' + #13#10#13#10 + Folders, mbConfirmation, MB_YESNO,
      ['Keep them' + #13#10 + 'They will be there if you install Shelf again.',
       'Delete everything' + #13#10 + 'Books, reading progress, captured chapters and settings.'],
      0) = IDNO then
    Result := MsgBox('Delete these folders and everything in them? This can''t be undone.'
      + #13#10#13#10 + Folders + Others, mbError, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

function DeleteFolder(Folder: String): Boolean;
begin
  Result := (Folder = '') or not DirExists(Folder) or DelTree(Folder, True, True, True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  LibraryGone, DataGone: Boolean;
  Left: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    if UninstallSilent then
      DeleteData := DeleteDataParam
    else
      DeleteData := AskToDeleteData;
  end
  else if CurUninstallStep = usPostUninstall then
  begin
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Shelf');
    if DeleteData then
    begin
      LibraryGone := DeleteFolder(LibraryFolder);
      DataGone := DeleteFolder(DataFolder);
      Left := '';
      if not LibraryGone then
        Left := Left + #13#10 + LibraryFolder;
      if not DataGone then
        Left := Left + #13#10 + DataFolder;
      if not UninstallSilent then
      begin
        if Left = '' then
          MsgBox('Shelf and its data are removed.', mbInformation, MB_OK)
        else
          MsgBox('Shelf is removed, but some files are in use and couldn''t be deleted. They are in:'
            + #13#10 + Left, mbError, MB_OK);
      end;
    end
    else if not UninstallSilent then
      MsgBox('Shelf is removed. Your books and reading progress are still here:'
        + #13#10#13#10 + LibraryFolder + #13#10 + DataFolder, mbInformation, MB_OK);
  end;
end;
