# Remote assistance

**English** · [Français](fr/remote-assistance.md) · [Español](es/remote-assistance.md) · [Italiano](it/remote-assistance.md) · [Deutsch](de/remote-assistance.md)

OpenUEM offers two ways to open the screen of a computer. RustDesk is the simplest with this
module: no certificate to import, no DNS name per computer and no inbound port on the
computers. VNC needs all three.

## RustDesk

The module can run a RustDesk ID server and relay. Turn on RustDesk server in Settings, in its own section, and save.
The module writes the address of the server and its key in the global RustDesk settings of the
console. The admin types nothing in the console.

```mermaid
flowchart LR
    A["Admin computer<br/>RustDesk client"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    C["Computer<br/>RustDesk client<br/>openuem-agent"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    subgraph NS8
        S["rustdesk-app<br/>hbbs and hbbr"]
    end
```

The server uses a block of fixed ports around a base port P, 11116 by default. hbbs listens on
P-1, P and P+2 in TCP and on P in UDP. hbbr listens on P+1 and P+3. The node opens all of them in
the firewall. P+2 and P+3 are the WebSocket ports, unused for now.

The block stays below 20000, out of the NS8 port allocator range. The first time, the module takes
the first free block from 11116, by steps of 5. The save is refused when a port of the block is in
use on the node, for example by another OpenUEM instance or by ns8-rustdesk, and the error
proposes the next free block. The base port can change at any time: the console sends the
address of the server to the computer at each session.

Install the RustDesk client:

- on each computer. When RustDesk is on, the enrollment commands of the Agents page install it
  with the agent (`--rustdesk` for Linux, `-RustDesk` for Windows). The agent configures RustDesk
  but does not install it.
- once on the admin computer, from <https://rustdesk.com/download>. The link of the console gives
  it the server and the key. You can also enter the ID server, the relay server and the key
  shown on the Agents page, under Settings, Network, ID/Relay server of the client.

The computers and the admin computer must reach the TCP and UDP ports of the block. A network
that only lets 80 and 443 out blocks RustDesk.

The console 0.12.0 puts the key in the `rustdesk://` link without escaping it, and the client
reads a `+` as a space ([open-uem/openuem-console#508](https://github.com/open-uem/openuem-console/issues/508)).
The module creates a key without `+` to avoid it. The key is in the backup.

Turning RustDesk off stops the server, closes the ports and removes the global RustDesk settings
the module wrote. A RustDesk setting saved for one tenant in the console wins over the global
one.

## VNC

The admin browser connects straight to the agent through VNC. NS8 is not on the path.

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
Settings, in the Certificate values section. Empty, it is the console host without its first label: `uem.example.org`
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
