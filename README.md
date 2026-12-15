# ns8-openuem

[OpenUEM](https://openuem.eu) endpoint management for [NethServer 8](https://github.com/NethServer/ns8-core):
inventory, software deployment, updates and remote assistance for Windows, Linux and macOS computers.

The admin console goes through Traefik. Agents connect straight to NATS on a public TCP port
(4433 by default) with a client certificate. OCSP is served by Traefik at `http://<host>/ocsp`.
Single sign-on with an NS8 user domain goes through Dex.

## Install

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

Then open the Settings page of the instance. The full documentation will follow.

## Enroll agents

Open the Agents page of the instance and show the install commands. Each command holds a token.
The token enrolls up to 10 computers and expires after 24 hours. The script trades it for the
agent certificates at `https://<host>/enroll/<token>`. The scripts live in `scripts/` of this repository.

Run the Linux command as root. Run the Windows command in PowerShell as administrator.

Then admit each new agent in the OpenUEM console, page Agents, menu `...`, Admit.
Admission sends the agent the certificate that encrypts VNC. Without it, remote assistance stays off.

## Remote assistance

The admin browser connects straight to the agent at `wss://<computer>.<DNS domain>:1443/ws`.
The DNS domain of the computers is a setting of the module. Empty, it is the console host without
its first label: `uem.example.org` gives `example.org`. The name is also written in the certificate
of the agent at admission: after a change, regenerate the certificates of the admitted agents in the console.

So `<computer>.<DNS domain>` must resolve from the admin computer, port 1443 of the agent must be open,
and the browser must accept the certificate of the computer, signed by the OpenUEM CA
(`https://<host>/enroll/ca.cer`), see below. The console connects to the agent on port 2022 for SFTP.

A VNC server must be installed on the computer:

- Linux: x11vnc, installed with the agent package. A graphical session must be open.
- Windows: TightVNC, UltraVNC or TigerVNC winvnc. OpenUEM recommends TightVNC, server only, not as a service:

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` with `/quiet` prints nothing, even when the file is missing: check the exit code, 0 means installed.
The agent reports the VNC server at its next report, hence the restart.

RustDesk needs the RustDesk client on the computer and the RustDesk settings of the organization in the console.

The browser opens the VNC proxy over a websocket. A websocket shows no certificate warning: when the browser
does not trust the certificate of the computer, it drops the connection without a word.

The quick way: open `https://<computer>.<DNS domain>:1443/` once and accept the certificate. The browser
reuses that exception for the websocket. It is lost when the browser restarts, and it is needed per computer.

The lasting way: import the OpenUEM CA once. On Linux, Chrome reads the user CA store of NSS
(`certutil` is in `nss-tools` or `libnss3-tools`):

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox has its own store: Settings, Privacy and Security, Certificates, Authorities, Import, and check
"Trust this CA to identify websites".

On Windows, after downloading the file from the Agents page:

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Restart the browser after the import.

Each click on Connect creates a new PIN on the computer. Type the PIN shown after the last click.

## Troubleshooting

The agent reports every 60 minutes. Restart it to force a report after a change.

### On the NS8 node

Replace `openuem1` with the instance name.

List the agents and what they reported:

```sh
runagent -m openuem1 podman exec postgres-app psql -U openuem -d openuem -Atc \
    "select hostname, agent_status, certificate_ready, vnc, vnc_proxy_port, sftp_port, ip from agents"
```

`certificate_ready` stays `f` until the agent is admitted and has sent a new report.

Check the services and the configuration:

```sh
runagent -m openuem1 systemctl --user list-units --all "*.service"
api-cli run module/openuem1/get-configuration
```

Read the logs of the instance:

```sh
journalctl _UID=$(id -u openuem1) --since -1h | grep -iE "error|cert"
```

Check the enrollment endpoint. A fake token must get 404:

```sh
curl -sk -o /dev/null -w "%{http_code}\n" https://<host>/enroll/AAAAAAAAAAAAAAAAAAAAAAAA
```

Check that the console reaches the SFTP port of an agent:

```sh
runagent -m openuem1 podman exec postgres-app bash -c "timeout 5 bash -c '</dev/tcp/<agent ip>/2022' && echo ok"
```

### On a Linux computer

```sh
systemctl status openuem-agent openuem-agent-updater
journalctl -u openuem-agent --since -1h
ls /etc/openuem-agent/certificates
grep -E "NATSServers|VNCProxyPort|SFTPPort" /etc/openuem-agent/openuem.ini
ss -ltnp | grep openuem-agent
firewall-cmd --list-ports
systemctl restart openuem-agent
```

`server.cer` and `server.key` show up in `certificates/` after the admission.
The VNC proxy listens on 1443 only while a session is open. SFTP listens on 2022 all the time.

If the agent fails with `status=216/GROUP`, the group is missing. The RPM does not create it:

```sh
groupadd -r openuem-agent
chgrp -R openuem-agent /etc/openuem-agent
systemctl restart openuem-agent openuem-agent-updater
```

### On a Windows computer

Run PowerShell as administrator. Without it, the certificates folder and the service return access denied.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

From the admin computer, check that the VNC proxy port of the agent is reachable during a session:

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

If the enrollment fails with "the underlying connection was closed", the command downloads an old
`enroll.ps1`. Update the instance and show the commands again.

If VNC fails with "Wrong authentication or server could not be reached" even with a fresh PIN, a
`tvnserver` from an earlier session may still run with the old password. The agent does not always stop it.
Check the start time, stop it, then click Connect again:

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

### In the browser of the admin

Open `https://<computer>.<DNS domain>:1443/` in the browser that opens the console.
A page with `{"message":"Not Found"}` and no certificate warning means the name resolves and the CA is trusted.
A certificate warning means the CA is not imported: accept it there for this session, or import the CA.
A name or connection error means DNS or the firewall.

A Linux computer may report its full name, for example `PC1.EXAMPLE.ORG`. The console then adds the DNS
domain again and opens `pc1.example.org.example.org`. Give the computer a short hostname, or add that name to DNS.

A wildcard DNS record, such as `*.example.org`, answers for every computer with the same address.
Add a record per computer, or an `/etc/hosts` line on the admin computer.
