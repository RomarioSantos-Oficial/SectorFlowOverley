# ============================================================
#   Assinatura Authenticode - SectorFlow Overley
# ============================================================
# Assina um ou mais executaveis (SectorFlow.exe e o instalador)
# com signtool (Windows SDK), SHA-256 + carimbo de tempo RFC 3161,
# e verifica a assinatura no final. Sem certificado, o build
# continua funcionando sem assinar (build_all.ps1 so chama este
# script quando um certificado e informado).
#
# Uso com arquivo PFX (senha SOMENTE pela variavel de ambiente,
# nunca na linha de comando, onde ficaria visivel no historico):
#   $env:SECTORFLOW_CERT_PASSWORD = "..."
#   .\build\sign.ps1 -Files dist\SectorFlow\SectorFlow.exe `
#       -PfxPath C:\cert\sectorflow.pfx
#
# Uso com certificado instalado no repositorio do Windows
# (ex.: token EV / Azure Trusted Signing ja provisionado):
#   .\build\sign.ps1 -Files app\SectorFlow_Setup_1.2.1.exe `
#       -CertThumbprint <thumbprint>
#   (adicione -MachineStore se o certificado estiver no
#    repositorio da maquina em vez do usuario atual)
#
# Requisito: signtool.exe do Windows SDK (componente
# "Windows SDK Signing Tools for Desktop Apps").
# ============================================================

param(
    [Parameter(Mandatory = $true)]
    [string[]]$Files,
    [string]$PfxPath = "",
    [string]$CertThumbprint = "",
    [switch]$MachineStore,
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"

if (-not $PfxPath -and -not $CertThumbprint) {
    throw "Informe -PfxPath ou -CertThumbprint. Sem certificado, nao chame este script: o build sem assinatura e o caminho suportado ate o certificado existir."
}
if ($PfxPath -and $CertThumbprint) {
    throw "Informe apenas um: -PfxPath ou -CertThumbprint."
}
if ($PfxPath -and -not (Test-Path -LiteralPath $PfxPath)) {
    throw "Certificado PFX nao encontrado: $PfxPath"
}
foreach ($file in $Files) {
    if (-not (Test-Path -LiteralPath $file)) {
        throw "Arquivo para assinar nao encontrado: $file"
    }
}

function Find-SignTool {
    $onPath = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    $kits = @(
        "${env:ProgramFiles(x86)}\Windows Kits\10\bin",
        "$env:ProgramFiles\Windows Kits\10\bin"
    )
    foreach ($kit in $kits) {
        if (-not (Test-Path -LiteralPath $kit)) { continue }
        $candidate = Get-ChildItem -LiteralPath $kit -Directory |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName "x64\signtool.exe" } |
            Where-Object { Test-Path -LiteralPath $_ } |
            Select-Object -First 1
        if ($candidate) { return $candidate }
    }
    throw "signtool.exe nao encontrado. Instale o Windows SDK (componente 'Windows SDK Signing Tools for Desktop Apps') ou adicione o signtool ao PATH."
}

$SignTool = Find-SignTool
Write-Host "signtool: $SignTool"

foreach ($file in $Files) {
    $signArgs = @("sign", "/fd", "SHA256", "/tr", $TimestampUrl, "/td", "SHA256")
    if ($PfxPath) {
        $signArgs += @("/f", $PfxPath)
        if ($env:SECTORFLOW_CERT_PASSWORD) {
            $signArgs += @("/p", $env:SECTORFLOW_CERT_PASSWORD)
        }
    } else {
        if ($MachineStore) { $signArgs += "/sm" }
        $signArgs += @("/sha1", ($CertThumbprint -replace "\s", ""))
    }
    $signArgs += $file

    Write-Host "Assinando $file ..."
    & $SignTool @signArgs
    if ($LASTEXITCODE -ne 0) {
        throw "signtool sign falhou para $file (codigo $LASTEXITCODE)."
    }

    & $SignTool verify /pa /v $file | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "signtool verify falhou para $file (codigo $LASTEXITCODE)."
    }
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -in @("NotSigned", "HashMismatch")) {
        throw "Assinatura invalida em ${file}: $($signature.Status)"
    }
    Write-Host "Assinado e verificado: $file ($($signature.Status), $($signature.SignerCertificate.Subject))"
}
