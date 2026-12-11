# ============================================================
#   Build Completo - SectorFlow Overley 1.3
#   Gera pacote portatil + instalador para Windows
# ============================================================
# Uso sem certificado (padrao atual): .\build\build_all.ps1
# Uso com certificado PFX (senha pela variavel de ambiente):
#   $env:SECTORFLOW_CERT_PASSWORD = "..."
#   .\build\build_all.ps1 -SignWithCert "C:\cert\cert.pfx"
# Uso com certificado no repositorio do Windows:
#   .\build\build_all.ps1 -CertThumbprint <thumbprint>
# ============================================================

param(
    [string]$SignWithCert = "",
    [string]$CertThumbprint = ""
)

# Assina (quando ha certificado) via build\sign.ps1. A senha do PFX
# vem de $env:SECTORFLOW_CERT_PASSWORD, nunca da linha de comando.
function Invoke-Signing {
    param([string[]]$Files)
    if ($SignWithCert) {
        & (Join-Path $PSScriptRoot "sign.ps1") -Files $Files -PfxPath $SignWithCert
    } elseif ($CertThumbprint) {
        & (Join-Path $PSScriptRoot "sign.ps1") -Files $Files -CertThumbprint $CertThumbprint
    } else {
        Write-Host "  Assinatura pulada (sem certificado): $($Files -join ', ')" -ForegroundColor Gray
        return
    }
    if ($LASTEXITCODE -ne 0) { throw "Assinatura falhou: $($Files -join ', ')" }
}

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ProjectRoot

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  SectorFlow Overley 1.3 - Build Completo" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verificar Python
Write-Host "[1/7] Verificando Python..." -ForegroundColor Yellow
$pythonVersion = python --version 2>&1
Write-Host "  $pythonVersion" -ForegroundColor Green

# 2. Usar o ambiente virtual do projeto
Write-Host "[2/7] Verificando dependencias..." -ForegroundColor Yellow
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Ambiente virtual nao encontrado: $PythonExe"
}
& $PythonExe -c "import PySide6, PyInstaller, websockets"
if ($LASTEXITCODE -ne 0) {
    throw "Dependencias de build ausentes. Execute: .venv\Scripts\python.exe -m pip install -r requirements-build.txt"
}
Write-Host "  Dependencias OK" -ForegroundColor Green

# 3. Gerar ícone e recursos do instalador
Write-Host "[3/7] Gerando icone multirresolucao..." -ForegroundColor Yellow
& $PythonExe "build\create_installer_assets.py"
if ($LASTEXITCODE -ne 0) {
    throw "Falha ao gerar os recursos do instalador."
}
Write-Host "  Icone e recursos OK" -ForegroundColor Green

# 4. Limpar build anterior
Write-Host "[4/7] Limpando builds anteriores..." -ForegroundColor Yellow
if (Test-Path "build\work") { Remove-Item -Recurse -Force "build\work" }
if (Test-Path "dist\SectorFlow") { Remove-Item -Recurse -Force "dist\SectorFlow" }
Write-Host "  Limpeza OK" -ForegroundColor Green

# 5. Build com PyInstaller
Write-Host "[5/7] Gerando executavel com PyInstaller..." -ForegroundColor Yellow
& $PythonExe -m PyInstaller --clean --noconfirm --workpath build\work build\SectorFlow.spec

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller falhou."
}

# Dados de sessão e caches pertencem ao usuário. As pastas precisam existir
# para o programa, mas nunca podem levar arquivos da máquina de desenvolvimento.
$PrivateDataDirectories = @(
    "online_debug",
    "online_profiles",
    "track_maps"
)
foreach ($PrivateDirectory in $PrivateDataDirectories) {
    $PrivatePath = Join-Path "dist\SectorFlow\_internal\data" $PrivateDirectory
    New-Item -ItemType Directory -Path $PrivatePath -Force | Out-Null
    $PrivateFiles = @(Get-ChildItem -LiteralPath $PrivatePath -File -Recurse -Force)
    if ($PrivateFiles.Count -ne 0) {
        throw "Build bloqueado: dados privados encontrados em $PrivatePath"
    }
}
Write-Host "  PyInstaller OK" -ForegroundColor Green

# Smoke test pos-build (sem abrir a GUI): exe existe, pacote sem os
# modulos Qt excluidos e tamanho registrado. Falha aqui = nao publicar.
$BuiltExe = "dist\SectorFlow\SectorFlow.exe"
if (-not (Test-Path $BuiltExe)) { throw "Smoke test: $BuiltExe nao foi gerado." }
$Forbidden = Get-ChildItem "dist\SectorFlow" -Recurse -File | Where-Object {
    $_.Name -match '^(Qt6WebEngine|QtWebEngineProcess|icudtl\.dat$)' -or $_.Extension -eq '.pak'
}
if ($Forbidden) { throw "Smoke test: arquivos Qt excluidos voltaram ao pacote: $($Forbidden.Name -join ', ')" }
$DistSizeMB = [math]::Round(((Get-ChildItem "dist\SectorFlow" -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host "  Smoke test OK - dist\SectorFlow com $DistSizeMB MB, sem WebEngine/.pak" -ForegroundColor Green

# Assina o executavel NO dist, antes da copia portatil, do ZIP e do
# instalador (o Inno empacota dist\SectorFlow): assinar so a copia
# em app\ deixava o instalador com o exe sem assinatura.
Invoke-Signing -Files @("dist\SectorFlow\SectorFlow.exe")

# 6. Copiar para pasta de distribuicao
Write-Host "[6/7] Preparando distribuicao..." -ForegroundColor Yellow
$OutputDir = "app\SectorFlow"
if (Test-Path $OutputDir) { Remove-Item -Recurse -Force $OutputDir }
Copy-Item -Recurse -Force "dist\SectorFlow" $OutputDir
foreach ($PrivateDirectory in $PrivateDataDirectories) {
    $PrivatePath = Join-Path "$OutputDir\_internal\data" $PrivateDirectory
    $PrivateFiles = @(Get-ChildItem -LiteralPath $PrivatePath -File -Recurse -Force)
    if ($PrivateFiles.Count -ne 0) {
        throw "Distribuicao bloqueada: dados privados encontrados em $PrivatePath"
    }
}
Write-Host "  Distribuido em: $OutputDir" -ForegroundColor Green

$PortableZip = Join-Path $ProjectRoot "app\SectorFlow_Portable_1.3.zip"
if (Test-Path $PortableZip) { Remove-Item -LiteralPath $PortableZip -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    (Resolve-Path $OutputDir).Path,
    $PortableZip,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $true
)
Write-Host "  Pacote portatil: $PortableZip (compressao Optimal)" -ForegroundColor Green

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  BUILD CONCLUIDO!" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Executavel:     $OutputDir\SectorFlow.exe" -ForegroundColor Green
Write-Host "  Pasta completa: $OutputDir\" -ForegroundColor Green
Write-Host ""
$InnoCandidates = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
)
$InnoCompiler = $InnoCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $InnoCompiler) {
    throw "Inno Setup 6 nao encontrado nos caminhos de sistema ou do usuario."
}
Write-Host "[7/7] Gerando instalador com Inno Setup 6..." -ForegroundColor Yellow
& $InnoCompiler "/Q" "build\sectorflow_installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou." }
Invoke-Signing -Files @("app\SectorFlow_Setup_1.3.exe")
Write-Host "  Instalador: app\SectorFlow_Setup_1.3.exe" -ForegroundColor Green
Write-Host ""
Write-Host "  Para distribuir SEM instalador:" -ForegroundColor Yellow
Write-Host "  Extraia SectorFlow_Portable_1.3.zip em uma pasta limpa e execute SectorFlow.exe" -ForegroundColor Yellow
Write-Host ""

# Hashes SHA256 dos artefatos finais (depois de assinar): publicar
# junto da release para o usuario conferir o download.
$HashFile = Join-Path $ProjectRoot "app\SHA256SUMS_1.3.txt"
$Artifacts = @($PortableZip, (Join-Path $ProjectRoot "app\SectorFlow_Setup_1.3.exe"))
$HashLines = foreach ($Artifact in $Artifacts) {
    $Hash = (Get-FileHash -LiteralPath $Artifact -Algorithm SHA256).Hash.ToLower()
    $SizeMB = [math]::Round(((Get-Item $Artifact).Length / 1MB), 1)
    Write-Host "  $(Split-Path $Artifact -Leaf): $SizeMB MB  SHA256 $Hash" -ForegroundColor Green
    "$Hash  $(Split-Path $Artifact -Leaf)"
}
Set-Content -LiteralPath $HashFile -Value $HashLines -Encoding ascii
Write-Host "  Hashes: $HashFile" -ForegroundColor Green
