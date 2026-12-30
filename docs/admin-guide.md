# Admin guide

**English** · [Français](fr/admin-guide.md) · [Español](es/admin-guide.md) · [Italiano](it/admin-guide.md) · [Deutsch](de/admin-guide.md)

This guide is for the NS8 administrator who runs the module and enrolls the computers. Remote
assistance has its own [guide](remote-assistance.md). How the module works inside is in
[architecture](architecture.md).

The examples use the instance `openuem1`.

## Install

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

The output of the command returns the instance name, for example `openuem1`.

## Pages of the module

**Status** shows the services, the number of enrolled agents, a link to the console, the
images and the volumes.

**Agents** shows the NATS address of the agents, the list of computers with their install
commands for Linux and Windows, and the RustDesk ID server, relay server and key to enter in
the RustDesk client of the admin computer. It also links to the OpenUEM CA certificate, for
remote assistance in the browser.

**Settings** is split into sections that each have their own Save: Console (host and Let's
Encrypt), Administrator (password), single sign-on, remote assistance with RustDesk (see
[remote assistance](remote-assistance.md#rustdesk)), Notifications (sender address) and
Certificate values (NATS port, organization, country and DNS domain of the computers). A Save
changes only the values of its own section. The other sections keep what you typed.

The daily work on the computers happens in the OpenUEM console, at `https://<host>/`.

## First configuration

On a new instance, **Settings** shows only Console, Certificate values and Administrator,
with one Save. Single sign-on, RustDesk and Notifications appear after the first save. A
warning says that the host, NATS port, organization, country and DNS domain of the computers
cannot change once a computer is enrolled, so choose them with care.

From the command line, send at least `host`, `admin_password`, `org_name` and `org_country`:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Later calls send only the fields to change. A request without `host` keeps the saved one.

Let's Encrypt needs a valid public domain name for `host`, pointing to the node. Set
`lets_encrypt` to `true` only then, or the certificate request fails. Without it, Traefik
serves a self-signed certificate. The enrollment does not depend on it: it has its own port and
certificate, see [Enroll agents](#enroll-agents).

The admin password is the password of the local `openuem` account of the console. It needs 12
to 64 characters, with an uppercase letter, a lowercase letter, a digit and one of
`. , _ + : @ % ^ = ~ -`. No other symbol is allowed. Empty keeps the current one.

### Fields written in the certificates

The first save creates the OpenUEM CA and the certificates of every service and of the agents.
These fields are written in them:

| Field | Default | Used for |
|---|---|---|
| `host` | none | console, NATS server name, OCSP URL `http://<host>/ocsp` |
| `nats_port` | 4433, or the next free port | public port where the agents connect |
| `org_name` | `OpenUEM` | organization of the certificates |
| `org_country` | none | two uppercase letters, for example `FR` |
| `org_province`, `org_locality`, `org_address` | empty | rest of the certificate subject |
| `agents_domain` | the host without its first label | name of each computer for remote assistance |

The organization fields refuse `, " ' \ = + < > ; #`: they go into the NATS authorization list.

Choose them before the first agent. While agents are enrolled, the module refuses to change
them, since every agent would lose the connection. Settings then shows them locked. Before
the first agent, a change creates every certificate again.

The NATS port must be outside the NS8 port allocator range, 20000 to 45000, and not used by
another module or process on the node. The module opens it in the firewall.

### Firewall

The computers reach two TCP ports of the node: the NATS port and the enrollment port. The
module opens both in the firewall. The enrollment port is chosen by the module, from 4434, and
is not shown in Settings. Read it in the environment of the instance, or in the `--port` of an
install command:

```sh
runagent -m openuem1 env | grep ENROLL_PORT
```

A network that lets only port 443 out blocks the enrollment. Open the enrollment port toward
the node.

### Single sign-on

Pick an NS8 user domain and an access group in Settings. Only members of that group can sign
in, and each of them gets full control of every computer. The group is mandatory: without it,
every user of the domain would get that control.

```sh
api-cli run module/openuem1/configure-module --data '{"user_domain": "example.org", "access_group": "uem-admins"}'
```

The console then shows a single sign-on button next to the local login. It goes through Dex
at `https://<host>/dex`, which checks the user and the group in the user domain. An account is
created in OpenUEM at the first sign-in.

The local `openuem` account keeps working. If the user domain is removed, single sign-on turns
off and only the local account remains. Send an empty `user_domain` to turn it off.

### Mail

OpenUEM sends its notifications through the cluster smarthost. The module copies the
smarthost settings into OpenUEM at each save and each time the smarthost changes. Without a
smarthost, no mail goes out and Settings shows a warning.

The sender is `noreply@<host>` unless `mail_from` is set.

## Enroll agents

Open the **Agents** page and click **Add computer**. Give the host name of the computer and an
optional description. The module shows the install commands once. They hold a token that
works one time and expires after 24 hours.

At enrollment the module signs a new certificate for this computer only. The token is then
spent. Do not keep the commands in a script, a ticket or a chat: anyone who runs them first gets
the certificate.

The page links a computer to its agent by host name. Use the name the computer reports, short or
full: only the first label is compared.

```mermaid
sequenceDiagram
    participant Admin
    participant UI as Agents page
    participant PC as Computer
    participant E as enrollment port on NS8
    participant N as NATS
    Admin->>UI: Add computer
    UI-->>Admin: commands with a single use token
    Admin->>PC: run the command
    PC->>E: GET /ca.cer, check its thumbprint
    PC->>E: GET /token, trusting the OpenUEM CA only
    E->>E: spend the token, sign a certificate for this computer
    E-->>PC: certificates, NATS address, agent version
    PC->>PC: install openuem-agent
    PC->>N: connect with the agent certificate
    Admin->>N: admit the agent in the console
    N-->>PC: VNC certificate
```

### Linux

Run the command in a shell as root. The script installs the `openuem-agent` deb or rpm
package, with EPEL on Enterprise Linux. It writes the certificates in
`/etc/openuem-agent/certificates`, sets the NATS server, the VNC proxy port 1443 and the SFTP
port 2022, and opens both ports in firewalld or ufw.

### Windows

Run the command in PowerShell as administrator. The script downloads the agent installer and
runs it with the certificates and the same ports.

### Enrollment port and certificate

The enrollment does not go through Traefik. The computers reach it with TLS on the enrollment
port, see [Firewall](#firewall). Its certificate is signed by the OpenUEM CA for the host. The
module issues it again when the host changes and after a restore or a clone. The certificate
lasts 825 days. A daily check renews it when fewer than 60 days are left, then restarts the
enrollment service. Each start of the service runs the same check. To renew it at once, run:

```sh
runagent -m openuem1 systemctl --user restart openuem-enroll
```

The command carries the SHA-256 thumbprint of the OpenUEM CA. The script downloads the CA from
the enrollment port, checks the thumbprint, then trusts that CA only. Let's Encrypt, a restart
or a reinstall of Traefik change nothing: the commands keep working until the token expires.

The script stops before it installs anything when:

- the CA does not match the command: "the CA of host:port does not match the install command".
  The command was made by another instance, or the certificates were created again;
- the server certificate is not valid for the host or not signed by the CA: "the certificate of
  host:port is not valid for host or not signed by the OpenUEM CA". The host name of the command
  leads to another server;
- the port does not answer: "port N of host is not reachable, check the firewall".

Commands shown before the update that moved the enrollment to its own port no longer work: they
get "the token was refused". Create new commands with **New install commands** in the menu of
the computer.

### Manage the computers

Each computer has a state. **Waiting for install** means the token is not used yet. **Enrolled**
means the computer has its certificate. **Token expired** means the token was not used in time.
**Revoked** means the certificate no longer works.

The menu of a computer offers three actions:

- **New install commands** creates a new token. Use it when the token expired, the commands
  were lost, or the computer was installed again. The current certificate stays valid until the
  computer enrolls with the new token, then it is revoked.
- **Revoke** revokes the certificate at once. The module restarts NATS, so the agent of this
  computer is cut off and every other agent reconnects within a few seconds.
- **Remove** revokes the certificate and removes the computer from the list. The agent stays in
  the OpenUEM console: delete it there too.

### Agents enrolled with the shared certificate

Older versions of the module gave every agent the same certificate. These agents keep working.
The Agents page lists them as agents with no computer. To give one its own certificate, add a
computer with the same host name and run its commands on it. The script replaces the
certificate and restarts the agent.

### Admit the agent

Each new agent shows up in the console, page Agents. Open its menu `...` and click Admit.
Admission sends the agent the certificate that encrypts VNC. Without it, remote assistance stays
off. The agent reports every 60 minutes: restart it to see the change at once.

## Backup, restore and clone

The module backup holds the secrets, the certificates, the RustDesk key and a dump of the OpenUEM
database. The
dump is taken at each backup and removed after it. The module must run during the backup, or
the backup fails.

The list of computers is in the backup, with the serial of each certificate. The enrollment
tokens are not in the backup and are not cloned. A restored or cloned instance never accepts a
token of the source: create new commands for the computers still waiting for install. The
enrollment port is chosen again on the target node and may change, which breaks nothing since
the old commands are void anyway.

A restore or a clone is a full copy: same host, same certificates, same database. The copy
lists the computers of the source, and its database holds the same agents.

### Restore

Use a restore after a failure, with the same host. A restore brings back the certificates and
the database. The agents reconnect once the host name leads to the new node and the NATS port
is open there. The NATS port stays the same.

If another instance of the same node holds that NATS port, the restored instance does not
start. Remove the other instance, then save the Settings of the restored one.

### Clone

Use a clone to move the instance to another node, with the same host. The clone starts at once
on the target node. Remove the source and lead the host name to the target node: the agents
follow, since the certificates and the NATS port are the same. Create the install commands
again on the clone, for the computers still waiting for install.

On the same node, the source holds the NATS port and the clone stays stopped. Remove the
source, then save the Settings of the clone to start it.

### A copy with another host

The host, the organization, the NATS port and the domain of the computers are locked while the
database of the copy holds enrolled agents. The agents of the source count, so a restored or
cloned instance refuses a new host with the same error as the source.

The lock does not apply to a clone on the same node while the source still runs: the clone has
no route and the host leads to the source. Save the Settings of that clone with a new host and
a NATS port that is free. On another node, and after a restore, the lock applies. Removing or
revoking a computer does not unlock it: those actions change the list of computers of NS8 and
the revocation list, not the agents in the database. No action of the module empties that
table. To run a separate instance with another host, install a new instance instead.

A new host, or any other locked field, creates a new CA on the copy, and new certificates. The
agents of the source do not trust that CA and stay with the source. A computer enrolled on the
copy before the change must be enrolled again with new install commands.

A restore, a clone and a move turn Let's Encrypt off, because the DNS may still point to the
old node. Turn it on again in Settings when the host name points to the new one.

## Update

An update restarts every container and applies the settings again, in case the console
changed its database schema.

The first update with the enrollment port chooses it, opens it in the firewall and starts the
enrollment server on it, with no new save of the Settings. Enrolled agents keep working.

## Uninstall

```sh
remove-module --no-preserve openuem1
```

The module closes the NATS, enrollment and RustDesk ports and releases the user domain. The agents stay installed on the
computers and try to reconnect. Remove them from the computers by hand.

## Troubleshooting

The agent reports every 60 minutes. Restart it to force a report after a change.

### On the NS8 node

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

Check the enrollment port from a computer. Download the CA, then send a fake token with that
CA as the only trust. It must get 404:

```sh
curl -sk -o ca.cer https://<host>:<port>/ca.cer
curl -s --cacert ca.cer -o /dev/null -w "%{http_code}\n" https://<host>:<port>/AAAAAAAAAAAAAAAAAAAAAAAA
```

`000` with a certificate error means the host name does not match the certificate. A timeout
means the port is closed between the computer and the node.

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

Run PowerShell as administrator. Without it, the certificates folder and the service return
access denied.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

If the enrollment fails with "the underlying connection was closed", the command downloads an
old `enroll.ps1`. Update the instance and show the commands again.

Remote assistance problems are covered in its [guide](remote-assistance.md#troubleshooting).
