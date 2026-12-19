#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Install the OpenUEM agent and enroll it into an NS8 OpenUEM instance.
# Usage, as administrator: $env:OPENUEM_TOKEN='<token>'; & .\enroll.ps1 -Server <host> [-CertHash <sha256>] [-RustDesk]
# The token comes from the Agents page of the module. It works once and expires after 24 hours.
# -RustDesk installs the RustDesk client: the agent configures it but does not install it.

param(
    [Parameter(Mandatory = $true)][string]$Server,
    [string]$CertHash = '',
    [switch]$RustDesk
)

$ErrorActionPreference = 'Stop'
$Releases = 'https://github.com/open-uem/openuem-agent/releases/download'
# renovate: datasource=github-releases depName=rustdesk/rustdesk
$RustDeskVersion = '1.5.5'

# Compiled, not a script block: .NET runs the TLS callback on a thread without a PowerShell runspace,
# where a script block fails and the request dies with "the underlying connection was closed"
$PinSource = @'
using System;
using System.Net.Security;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
public static class OpenUemPin {
    public static string Hash;
    public static bool Check(object sender, X509Certificate cert, X509Chain chain, SslPolicyErrors errors) {
        using (SHA256 sha = SHA256.Create()) {
            return BitConverter.ToString(sha.ComputeHash(cert.GetRawCertData())).Replace("-", "") == Hash;
        }
    }
}
'@

function Get-Bundle {
    if (-not $env:OPENUEM_TOKEN) { throw 'OPENUEM_TOKEN is not set' }
    $request = [Net.HttpWebRequest]::Create("https://$Server/enroll/$($env:OPENUEM_TOKEN)?format=json")
    if ($CertHash) {
        # A self-signed console certificate is trusted through its pinned hash, never skipped blindly
        if (-not ('OpenUemPin' -as [type])) { Add-Type -TypeDefinition $PinSource }
        [OpenUemPin]::Hash = $CertHash.ToUpper()
        $request.ServerCertificateValidationCallback = [Delegate]::CreateDelegate(
            [Net.Security.RemoteCertificateValidationCallback], [OpenUemPin].GetMethod('Check'))
    }
    try { $response = $request.GetResponse() }
    catch [Net.WebException] {
        # The pin is taken when the commands are shown: a restart of Traefik or a new Let's Encrypt certificate changes it
        if ($_.Exception.Status -eq [Net.WebExceptionStatus]::TrustFailure) {
            throw "The certificate of $Server changed since the commands were shown: create new install commands for this computer"
        }
        if ($_.Exception.Response) { throw 'The token was refused: it expired or was already used, or the server cannot sign the certificate now' }
        throw
    }
    try {
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        return $reader.ReadToEnd() | ConvertFrom-Json
    }
    finally { $response.Close() }
}

# The agent looks for C:\Program Files\RustDesk\rustdesk.exe, where the MSI installs it
function Install-RustDesk($dir) {
    if (Test-Path "$env:ProgramFiles\RustDesk\rustdesk.exe") { return }
    $msi = Join-Path $dir 'rustdesk.msi'
    Invoke-WebRequest -UseBasicParsing -OutFile $msi `
        "https://github.com/rustdesk/rustdesk/releases/download/$RustDeskVersion/rustdesk-$RustDeskVersion-x86_64.msi"
    $msiRun = Start-Process -Wait -PassThru -FilePath msiexec.exe -ArgumentList @('/i', "`"$msi`"", '/qn')
    if ($msiRun.ExitCode -ne 0) { throw "The RustDesk installer failed with exit code $($msiRun.ExitCode)" }
}

function Main {
    $admin = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not $admin.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run PowerShell as administrator' }
    # Windows PowerShell 5.1 may still default to TLS 1.0, which Traefik refuses
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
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
        # Start-Process joins the arguments with spaces and quotes nothing: a TEMP path with a space would split
        $setupArgs = @(
            "/server=$($bundle.server)", "/cacert=`"$dir\ca.cer`"", "/cert=`"$dir\agent.cer`"", "/key=`"$dir\agent.key`"",
            "/sftpcert=`"$dir\sftp.cer`"", '/sftp=2022', '/vnc=1443', '/VERYSILENT')
        $setupRun = Start-Process -Wait -PassThru -FilePath $setup -ArgumentList $setupArgs
        if ($setupRun.ExitCode -ne 0) { throw "The agent installer failed with exit code $($setupRun.ExitCode)" }
        if ((Get-Service openuem-agent -ErrorAction SilentlyContinue).Status -ne 'Running') {
            throw 'The openuem-agent service is not running after the installation'
        }
        if ($RustDesk) { Install-RustDesk $dir }
        Write-Host "OpenUEM agent enrolled into $($bundle.server)"
    }
    finally { Remove-Item -Recurse -Force $dir }
}

# Called last: a truncated download runs nothing
Main
