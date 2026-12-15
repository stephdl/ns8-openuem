#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Install the OpenUEM agent and enroll it into an NS8 OpenUEM instance.
# Usage, as administrator: $env:OPENUEM_TOKEN='<token>'; & .\enroll.ps1 -Server <host> [-CertHash <sha256>]
# The token comes from the Agents page of the module. It expires after 24 hours.

param(
    [Parameter(Mandatory = $true)][string]$Server,
    [string]$CertHash = ''
)

$ErrorActionPreference = 'Stop'
$Releases = 'https://github.com/open-uem/openuem-agent/releases/download'

function Get-Bundle {
    if (-not $env:OPENUEM_TOKEN) { throw 'OPENUEM_TOKEN is not set' }
    $url = "https://$Server/enroll/$($env:OPENUEM_TOKEN)?format=json"
    if (-not $CertHash) { return Invoke-RestMethod -UseBasicParsing $url }
    # A self-signed console certificate is trusted through its pinned hash, never skipped blindly
    $previous = [Net.ServicePointManager]::ServerCertificateValidationCallback
    $pin = $CertHash.ToUpper()
    [Net.ServicePointManager]::ServerCertificateValidationCallback = {
        param($sender, $cert, $chain, $errors)
        $sha = [Security.Cryptography.SHA256]::Create()
        ([BitConverter]::ToString($sha.ComputeHash($cert.GetRawCertData())) -replace '-', '') -eq $pin
    }.GetNewClosure()
    try { return Invoke-RestMethod -UseBasicParsing $url }
    finally { [Net.ServicePointManager]::ServerCertificateValidationCallback = $previous }
}

function Main {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $bundle = Get-Bundle
    $dir = Join-Path $env:TEMP 'openuem-enroll'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    try {
        foreach ($name in 'ca.cer', 'sftp.cer', 'agent.cer', 'agent.key') {
            [IO.File]::WriteAllBytes((Join-Path $dir $name), [Convert]::FromBase64String($bundle.files.$name))
        }
        $v = $bundle.version
        $setup = Join-Path $dir 'setup.exe'
        Invoke-WebRequest -UseBasicParsing -OutFile $setup "$Releases/v$v/openuem-agent_${v}_amd64.exe"
        Start-Process -Wait -FilePath $setup -ArgumentList @(
            "/server=$($bundle.server)", "/cacert=$dir\ca.cer", "/cert=$dir\agent.cer", "/key=$dir\agent.key",
            "/sftpcert=$dir\sftp.cer", '/sftp=2022', '/vnc=1443', '/VERYSILENT')
        Write-Host "OpenUEM agent enrolled into $($bundle.server)"
    }
    finally { Remove-Item -Recurse -Force $dir }
}

# Called last: a truncated download runs nothing
Main
