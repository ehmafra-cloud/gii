; Instalador do GII (Inno Setup 6). Montado por .github/workflows/release.yml
; Nunca apaga nem substitui: dados, resultados, logs, .env, app.yaml e experimento.yaml.
[Setup]
AppId={{6B0B7E0F-3C0D-4B6E-9A55-6A1D0C7F2E61}
AppName=GII
AppVersion={#Versao}
AppPublisher=Projeto GII
AppPublisherURL=https://github.com/ehmafra-cloud/gii
DefaultDirName={sd}\GII
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=GII_janela_unica
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
OutputDir=..\saida
OutputBaseFilename=GII-Setup
UninstallDisplayName=GII
UninstallDisplayIcon={app}\GII.exe

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[InstallDelete]
; Só o programa: numa atualização, arquivo antigo não pode sobrar.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\src"

[Files]
Source: "..\pacote\*"; DestDir: "{app}"; Excludes: "\configs\app.yaml,\configs\experimento.yaml,\.env"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\pacote\configs\app.yaml"; DestDir: "{app}\configs"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\pacote\configs\experimento.yaml"; DestDir: "{app}\configs"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\pacote\.env"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{autoprograms}\GII"; Filename: "{app}\GII.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\GII"; Filename: "{app}\GII.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\GII.exe"; Description: "Abrir o GII agora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\src"
