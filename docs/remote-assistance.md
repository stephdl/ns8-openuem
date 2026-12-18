# Remote assistance

Remote assistance opens the screen of a computer in the admin browser, through VNC. The browser
connects straight to the agent. NS8 is not on the path.

```mermaid
flowchart LR
    B[Admin browser] -- "https://host/<br/>console" --> NS8["NS8<br/>OpenUEM console"]
    B -- "wss://computer.domain:1443/ws<br/>certificate of the OpenUEM CA" --> P
    NS8 -- "SFTP :2022" --> P
    subgraph PC[Computer]
        P["openuem-agent<br/>VNC proxy"] --> V["VNC server<br/>x11vnc, TightVNC"]
    end
```

Four things must be true:

1. The agent is admitted in the console, so it has the certificate that encrypts VNC.
2. A VNC server is installed on the computer.
3. `<computer>.<DNS domain>` resolves from the admin computer, and port 1443 of the computer is
   open.
4. The admin browser trusts the OpenUEM CA.

## DNS domain of the computers

The console opens `<computer>.<DNS domain>`. The DNS domain is a setting of the module, in
Settings, Advanced. Empty, it is the console host without its first label: `uem.example.org`
gives `example.org`.

The name is also written in the certificate of the agent at admission. After a change,
regenerate the certificates of the admitted agents in the console. The module refuses the
change while agents are enrolled.

A Linux computer may report its full name, for example `PC1.EXAMPLE.ORG`. The console then adds
the DNS domain again and opens `pc1.example.org.example.org`. Give the computer a short hostname,
or add that name to DNS.

A wildcard DNS record, such as `*.example.org`, answers for every computer with the same
address. Add a record per computer, or an `/etc/hosts` line on the admin computer.

## VNC server

### Linux

The agent package installs x11vnc. A graphical session must be open on the computer.

### Windows

The agent works with TightVNC, UltraVNC or TigerVNC winvnc. OpenUEM recommends TightVNC, server
only, not as a service:

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` with `/quiet` prints nothing, even when the file is missing: check the exit code, 0
means installed. The agent reports the VNC server at its next report, hence the restart.

### RustDesk

RustDesk needs the RustDesk client on the computer and the RustDesk settings of the
organization in the console.

## Trust the OpenUEM CA

The browser opens the VNC proxy over a websocket. A websocket shows no certificate warning:
when the browser does not trust the certificate of the computer, it drops the connection
without a word.

The quick way: open `https://<computer>.<DNS domain>:1443/` once and accept the certificate.
The browser reuses that exception for the websocket. It is lost when the browser restarts, and
it is needed per computer.

The lasting way: import the OpenUEM CA once. It is on the Agents page, and at
`https://<host>/enroll/ca.cer`.

On Linux, Chrome reads the user CA store of NSS (`certutil` is in `nss-tools` or
`libnss3-tools`):

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox has its own store: Settings, Privacy and Security, Certificates, Authorities, Import,
and check "Trust this CA to identify websites".

On Windows, after downloading the file from the Agents page:

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Restart the browser after the import.

## Connect

Each click on Connect creates a new PIN on the computer. Type the PIN shown after the last
click.

## Troubleshooting

Open `https://<computer>.<DNS domain>:1443/` in the browser that opens the console, while a
session is open. The VNC proxy listens only then.

- A page with `{"message":"Not Found"}` and no certificate warning: the name resolves and the
  CA is trusted.
- A certificate warning: the CA is not imported. Accept it there for this session, or import
  the CA.
- A name or connection error: DNS or the firewall.

From a Windows admin computer, check the port during a session:

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

If VNC fails with "Wrong authentication or server could not be reached" even with a fresh PIN,
a `tvnserver` from an earlier session may still run with the old password. The agent does not
always stop it. Check the start time, stop it, then click Connect again:

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

On the NS8 node, `vnc` and `vnc_proxy_port` of the agents table show what each agent reported.
See the [admin guide](admin-guide.md#on-the-ns8-node).
