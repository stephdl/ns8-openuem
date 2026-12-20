#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Install the OpenUEM agent and enroll it into an NS8 OpenUEM instance.
# Usage, as administrator: $env:OPENUEM_TOKEN='<token>'; & .\enroll.ps1 -Server <host> -Port <port> -CaHash <sha256> [-RustDesk]
# The token comes from the Agents page of the module. It works once and expires after 24 hours.
# -CaHash is the SHA-256 of the OpenUEM CA: the script trusts the enrollment port through this CA only.
# -RustDesk installs the RustDesk client: the agent configures it but does not install it.

param(
    [Parameter(Mandatory = $true)][string]$Server,
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$CaHash,
    [switch]$RustDesk
)

$ErrorActionPreference = 'Stop'
$Releases = 'https://github.com/open-uem/openuem-agent/releases/download'
# renovate: datasource=github-releases depName=rustdesk/rustdesk
$RustDeskVersion = '1.5.5'

# Compiled, not a script block: .NET runs the TLS callback on a thread without a PowerShell runspace,
# where a script block fails and the request dies with "the underlying connection was closed"
$TrustSource = @'
using System;
using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
public static class OpenUemCa {
    public static byte[] Ca;
    public static bool AcceptAll(object sender, X509Certificate cert, X509Chain chain, SslPolicyErrors errors) {
        return true;
    }
    // Trusts the OpenUEM CA only, and only for this request. A wrong host name still fails.
    public static bool Check(object sender, X509Certificate cert, X509Chain chain, SslPolicyErrors errors) {
        if ((errors & ~SslPolicyErrors.RemoteCertificateChainErrors) != SslPolicyErrors.None) { return false; }
        using (X509Chain own = new X509Chain()) {
            own.ChainPolicy.ExtraStore.Add(new X509Certificate2(Ca));
            own.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
            own.ChainPolicy.VerificationFlags = X509VerificationFlags.AllowUnknownCertificateAuthority;
            if (!own.Build(new X509Certificate2(cert))) { return false; }
            X509Certificate2 root = own.ChainElements[own.ChainElements.Count - 1].Certificate;
            return Convert.ToBase64String(root.RawData) == Convert.ToBase64String(Ca);
        }
    }
}
'@

# GET a path of the enrollment port. $Trust is a method of OpenUemCa. No keep-alive: a reused
# connection would skip the certificate check of the next request.
function Get-EnrollBytes($Path, $Trust) {
    $request = [Net.HttpWebRequest]::Create("https://${Server}:$Port/$Path")
    $request.KeepAlive = $false
    $request.ServerCertificateValidationCallback = [Delegate]::CreateDelegate(
        [Net.Security.RemoteCertificateValidationCallback], [OpenUemCa].GetMethod($Trust))
    try { $response = $request.GetResponse() }
    catch [Net.WebException] {
        $status = $_.Exception.Status
        $trust = $status -eq [Net.WebExceptionStatus]::TrustFailure
        $unreachable = $status -eq [Net.WebExceptionStatus]::ConnectFailure -or $status -eq [Net.WebExceptionStatus]::Timeout
        # PowerShell 7 reports UnknownError: the cause is in the inner exceptions
        for ($inner = $_.Exception.InnerException; $inner; $inner = $inner.InnerException) {
            if ($inner -is [Security.Authentication.AuthenticationException]) { $trust = $true }
            if ($inner -is [Net.Sockets.SocketException]) { $unreachable = $true }
        }
        if ($trust) { throw "The certificate of ${Server}:$Port is not valid for $Server or not signed by the OpenUEM CA" }
        if ($unreachable) { throw "Port $Port of $Server is not reachable, check the firewall" }
        if ($_.Exception.Response) { throw 'The token was refused: it expired or was already used, or the server cannot sign the certificate now' }
        throw
    }
    try {
        $buffer = New-Object IO.MemoryStream
        $response.GetResponseStream().CopyTo($buffer)
        return , $buffer.ToArray()
    }
    finally { $response.Close() }
}

function Get-Bundle {
    if (-not $env:OPENUEM_TOKEN) { throw 'OPENUEM_TOKEN is not set' }
    if (-not ('OpenUemCa' -as [type])) { Add-Type -TypeDefinition $TrustSource }
    # Not trusted yet, so no token is sent here: the thumbprint of the command decides
    $ca = [Security.Cryptography.X509Certificates.X509Certificate2]::new((Get-EnrollBytes 'ca.cer' 'AcceptAll'))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $hash = -join ($sha.ComputeHash($ca.RawData) | ForEach-Object { $_.ToString('x2') }) }
    finally { $sha.Dispose() }
    if ($hash -ne $CaHash.ToLower()) { throw "The CA of ${Server}:$Port does not match the install command" }
    [OpenUemCa]::Ca = $ca.RawData
    $json = [Text.Encoding]::UTF8.GetString((Get-EnrollBytes "$($env:OPENUEM_TOKEN)?format=json" 'Check'))
    return $json | ConvertFrom-Json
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
    # Windows PowerShell 5.1 may still default to TLS 1.0, which the enrollment server refuses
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
