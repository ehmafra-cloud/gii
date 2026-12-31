# Monta saida\GII-Setup.exe. Roda no Windows do GitHub, a partir da raiz do repositório.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$versao = python -c "import re; print(re.search(r'^version = .([0-9.]+)', open('pyproject.toml', encoding='utf-8').read(), re.M)[1])"
Remove-Item pacote, saida, build_python -Recurse -Force -ErrorAction SilentlyContinue
New-Item pacote, saida -ItemType Directory | Out-Null

# Python próprio: o pacote oficial do Python no NuGet funciona de qualquer pasta.
nuget install python -Version 3.12.10 -OutputDirectory build_python -ExcludeVersion -Source https://api.nuget.org/v3/index.json
Copy-Item build_python\python\tools pacote\python -Recurse
$py = "pacote\python\python.exe"
& $py -m pip install --disable-pip-version-check --no-warn-script-location -c requirements.lock .
& $py -m pip uninstall -y gii
# O GII roda da pasta src, ao lado, e não de uma cópia dentro do Python.
Set-Content pacote\python\Lib\site-packages\gii.pth "..\..\..\src" -Encoding ascii

git archive --format=zip -o pacote.zip HEAD src configs docs skill .streamlit pyproject.toml README.md .env.example
Expand-Archive pacote.zip pacote
Remove-Item pacote.zip
Copy-Item .env.example pacote\.env
Copy-Item installer\gii.bat pacote\
& $py -m compileall -q pacote\python\Lib\site-packages

$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /codepage:65001 /out:pacote\GII.exe /r:System.Windows.Forms.dll /r:System.Drawing.dll installer\GII.cs

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup -y --no-progress }
& $iscc /Q "/DVersao=$versao" installer\GII.iss
$soma = (Get-FileHash saida\GII-Setup.exe -Algorithm SHA256).Hash.ToLower()
Set-Content saida\GII-Setup.exe.sha256.txt "$soma  GII-Setup.exe" -Encoding ascii
Get-Item saida\* | Format-Table Name, Length
