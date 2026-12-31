# Instala, usa, reinstala e desinstala, como faria uma pessoa.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$app = "C:\Pasta com espaço\GII"
function Instalar { Start-Process saida\GII-Setup.exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$app`"" -Wait -PassThru | ForEach-Object { if ($_.ExitCode) { throw "instalador saiu com $($_.ExitCode)" } } }
function Conferir($condicao, $texto) { if (-not $condicao) { throw "FALHOU: $texto" }; "OK: $texto" }

Instalar
# Sem o Python do GitHub no caminho: precisa funcionar num computador sem Python.
$env:PATH = "$env:WINDIR\System32;$env:WINDIR"
$env:GII_SEM_NAVEGADOR = "1"
& "$app\gii.bat" version
& "$app\python\python.exe" -X utf8 installer\conferir.py
& "$app\gii.bat" verify
& "$app\gii.bat" update

$janela = Start-Process "$app\GII.exe" -PassThru
$resposta = $null
foreach ($i in 1..120) {
    try { $resposta = Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing -TimeoutSec 2; break } catch { Start-Sleep 1 }
}
if (-not $resposta) { Get-Content "$app\logs\janela.txt" }
Conferir ($resposta.StatusCode -eq 200) "GII.exe abriu o programa"
Start-Sleep 3
$janela.CloseMainWindow() | Out-Null
Conferir ($janela.WaitForExit(15000)) "a janela fecha"
Start-Sleep 2
$ligado = $true
try { Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing -TimeoutSec 2 | Out-Null } catch { $ligado = $false }
Conferir (-not $ligado) "fechar a janela desliga o programa"

Add-Content "$app\.env" "# minha linha"
Add-Content "$app\configs\experimento.yaml" "# minha linha"
New-Item "$app\dados\brutos" -ItemType Directory -Force | Out-Null
Set-Content "$app\dados\brutos\meu.txt" "dado"
Instalar
foreach ($arquivo in ".env", "configs\experimento.yaml") { Conferir ((Get-Content "$app\$arquivo" -Raw) -match "minha linha") "atualizar mantém $arquivo" }
Conferir (Test-Path "$app\dados\brutos\meu.txt") "atualizar mantém os dados"

Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
foreach ($i in 1..60) { if (-not (Test-Path "$app\GII.exe")) { break }; Start-Sleep 1 }
Conferir (-not (Test-Path "$app\GII.exe")) "desinstalar tira o programa"
Conferir ((Test-Path "$app\dados\brutos\meu.txt") -and (Test-Path "$app\.env")) "desinstalar mantém os dados e o .env"
