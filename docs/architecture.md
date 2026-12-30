# Architecture

**English** · [Français](fr/architecture.md) · [Español](es/architecture.md) · [Italiano](it/architecture.md) · [Deutsch](de/architecture.md)

How ns8-openuem works inside. For the daily use of the module, see the
[admin guide](admin-guide.md).

## Network

```mermaid
flowchart LR
    subgraph Computers["Computers, anywhere"]
        AG["openuem-agent<br/>VNC proxy :1443<br/>SFTP :2022"]
    end
    A[Admin browser]
    subgraph NS8["NS8 node"]
        T["Traefik :80 :443"]
        FW["firewall<br/>service openuemN"]
        E["openuem-enroll<br/>on the node<br/>TLS :ENROLL_PORT"]
        subgraph Pod["rootless pod openuem"]
            CON["console :1323"]
            DEX["Dex :5556"]
            OCSP["OCSP responder :8000"]
            NATS["NATS :NATS_PORT"]
            RD["RustDesk hbbs, hbbr<br/>:P-1 to :P+3"]
        end
    end
    AG -- "TLS, client certificate" --> FW --> NATS
    AG -- "http://host/ocsp" --> T
    AG -- "https://host:ENROLL_PORT/token" --> FW --> E
    A -- "https://host/" --> T
    T -- "/" --> CON
    T -- "/dex" --> DEX
    T -- "/ocsp" --> OCSP
    T -- "/enroll/ca.cer" --> E
    AG -. "RustDesk" .-> FW --> RD
    A -. "wss :1443" .-> AG
    CON -. "SFTP :2022" .-> AG
```

The module asks NS8 for four local TCP ports, in this order: console, OCSP, Dex, enrollment.
They listen on 127.0.0.1 only, and Traefik routes to them:

| Route | Target | Notes |
|---|---|---|
| `https://<host>/` | console | HTTPS with a certificate of the OpenUEM CA, Traefik skips the check |
| `https://<host>/dex` | Dex | only when single sign-on is on |
| `https://<host>/enroll` | enrollment server | prefix stripped, serves `ca.cer` only |
| `http://<host>/ocsp` | OCSP responder | plain HTTP, like every OCSP responder |

NATS is the only public port of the pod when RustDesk is off. It is a setting of the module,
4433 by default, and not taken from the NS8 allocator. The NATS port of a second instance on the
node starts at the next free port. The port must stay outside the allocator range, 20000 to
45000.

The enrollment server, outside the pod, has its own public TCP port, ENROLL_PORT. It is chosen
the same way, from 4434, and is not shown in Settings. configure-module moves it when it is taken
by another OpenUEM instance, by the NATS port or by the RustDesk block: the admin never gets an
error for it. A restore does not copy it, so the target node chooses it again. The firewall
service of the instance opens the NATS port, the enrollment port and the RustDesk block.

When RustDesk is on, the pod also publishes the RustDesk block: P-1 to P+3 in TCP and P in UDP,
11116 by default. The NS8 allocator cannot give it: hbbs needs a UDP port with the same number as
its main TCP port, and the allocator gives TCP and UDP ports apart. The block stays below 20000.
configure-module refuses a block where a port is used by another OpenUEM instance, by the NATS
port or by any process of the node, and proposes the next free one. The ports are published at
pod creation: turning RustDesk on or off, or a new base port, recreates the pod.

NATS checks the OCSP status of each client certificate at `http://<host>/ocsp`. Inside the pod
the host name leads to Dex, so NATS goes through the node Traefik as an HTTP proxy, reached at
`cluster-localnode`. The configure action waits for the OCSP route before it starts the
services: until it exists, NATS refuses every client.

The pod uses the default pasta network, so NATS logs the real address of the agents. The node
services, ldapproxy, the smarthost and Traefik, are reached at `cluster-localnode`.

## Containers

```mermaid
flowchart TB
    POD["openuem.service<br/>creates the pod"] --> PG["postgres-app<br/>PostgreSQL"]
    PG --> CERTS["openuem-certs<br/>oneshot, creates missing certificates"]
    CERTS --> OCSP["ocsp-app"]
    OCSP --> NATS["nats-app"]
    NATS --> W1["openuem-worker@notifications"]
    NATS --> W2["openuem-worker@cert-manager"]
    NATS --> W3["openuem-worker@agents"]
    NATS --> CON["console-app"]
    POD -.-> DEX["dex-app<br/>only with single sign-on"]
    CERTS --> ENR["openuem-enroll<br/>Python, outside the pod"]
    TIMER["openuem-enroll-renew.timer<br/>daily"] -.-> ENR
```

Every unit binds to `openuem.service`. Each unit waits for the one it needs: PostgreSQL must
accept connections, the OCSP responder must answer its health check before NATS starts.

`openuem-certs` runs the `create-certs.sh` script of the cert-manager image. It creates only the
missing certificates, then writes the NATS configuration. Certificate login is off, so it never
creates the admin certificate. It adds `ocsp_cache: { type: none }` to the NATS configuration:
by default NATS keeps each OCSP answer for a day, so a revoked certificate would still connect.

The cert-manager worker uses the CA key to sign the VNC certificate of each admitted agent. The
enrollment server uses it through a short-lived cert-manager container to sign the agent
certificates.

`openuem-restart` starts the pod, or restarts every unit when a value read by the units changed.
systemd does not restart the children of the pod by itself, so the script lists them all.

## Module state

```mermaid
flowchart TB
    UI["Module UI<br/>Status, Agents, Settings"] -- actions --> ACT["configure-module<br/>get-configuration<br/>add-computer, list-computers<br/>reissue, revoke, remove-computer"]
    subgraph State["state/ (backed up)"]
        S1["secrets/<br/>postgres.env, openuem.env,<br/>console.env, dex.env"]
        S2["certificates/<br/>CA, NATS, OCSP, console,<br/>workers, agents"]
        S3["certs-signature.json<br/>fields written in the certificates"]
        S5["computers.json<br/>declared computers and their serials"]
        S4["openuem.pg_dump<br/>during the backup only"]
        S5["rustdesk/<br/>id_ed25519, id_ed25519.pub"]
    end
    ACT --> State
    ACT --> APPLY["bin/openuem-apply-config"]
    APPLY -- "login methods, admin password,<br/>smarthost, RustDesk, single sign-on" --> DB[(PostgreSQL)]
    EV["events<br/>smarthost-changed<br/>user-domain-changed"] --> APPLY
```

The non-secret settings live in `state/environment`, read by the systemd units. The database,
NATS JetStream and Dex keep their data in podman volumes: `pgdata`, `jetstream` and `dex-data`.
Only the database goes into the backup, as a dump.

`openuem-apply-config` writes the NS8 settings into the OpenUEM database. It waits for the
console, which creates its tables and the `openuem` account at the first start. Then it turns
off certificate login and self registration, sets the admin password as an argon2id hash,
copies the smarthost, writes the RustDesk server in the global row of `rustdesks`, and configures
single sign-on. It runs under a lock: configure-module,
the update and the two events can call it at the same time.

## Certificates

`certs-signature.json` keeps the host and the organization fields written in the certificates.
At each configure, a change of these fields with no agent removes every certificate:
`openuem-certs` creates them again at the next start. With agents, the validation refuses the
change. The NATS port and the DNS domain of the computers are locked the same way.

The module counts the agents in the database. When the database does not answer, the count is
unknown and the change is refused too: a wrong count would remove the CA of enrolled agents.

Dex gets its own self-signed certificate for the host. Inside the pod the host name leads to
127.0.0.2, where Dex answers on 443. The console trusts that certificate and reaches the issuer
without Let's Encrypt.

## Enrollment

Each computer gets its own agent certificate, signed at enrollment. The admin declares the
computer first. Its install commands hold a single use token, not a certificate.

```mermaid
sequenceDiagram
    participant UI as Agents page
    participant A as add-computer
    participant S as openuem-enroll
    participant CM as cert-manager container
    participant PC as enroll.sh or enroll.ps1
    UI->>A: host name, browser public key
    A->>A: computer record, token for 24 hours
    A->>A: thumbprint of the OpenUEM CA, enrollment port
    A-->>UI: commands, sealed for the browser
    PC->>S: GET /ca.cer, no trust yet, no token
    PC->>PC: check the thumbprint
    PC->>S: GET /token, TLS trusting the OpenUEM CA only
    S->>S: spend the token
    S->>CM: client-cert --type agent --name "OpenUEM Agent"
    CM->>CM: save the certificate in the database
    CM-->>S: certificate and key
    S->>S: store the serial in computers.json
    S-->>PC: CA, agent cert and key, SFTP cert, NATS address, agent version
```

NATS maps a client to its permissions by the certificate subject. Every agent certificate has
the subject `CN=OpenUEM Agent,OU=agent,...`, so it gets the agent permissions. The agent itself
does not read its certificate: it only loads `agent.cer` and `agent.key`.

The token is spent before the signature, so two requests with the same token cannot both get a
certificate. When the signature fails, for example with the pod stopped, the server answers 503
and gives the token back. The signature takes about two seconds.

`computers.json` holds the computers and the serial of their current certificate. It is backed
up, as the serials match the `certificates` table of the database. The token table,
`secrets/enroll-tokens.json`, holds only SHA-256 digests of the tokens and the computer each one
belongs to. It is left out of the backup and of the clone. One answer, 404, covers every refused
token. The server logs the client address and the status, never the path, since it holds the
token.

The core keeps task output in Redis for hours. The UI sends a public key with `add-computer` and
`reissue-computer`, and the commands come back encrypted for the browser, RSA-OAEP wrapping an
AES-GCM key. Without a key, as with `api-cli`, the output is in clear.

### Revocation

`revoke-computer` and `remove-computer` add the serial to the `revocations` table. The OCSP
responder reads that table, and NATS asks it at each connection. NATS checks a certificate only
when the client connects, so the action then restarts `nats-app` alone, with
`--job-mode=ignore-dependencies`: a plain restart goes up the `Requires=` of `openuem.service`
and restarts the whole pod. The other agents reconnect at once.

`reissue-computer` makes a new token and keeps the current certificate. When the computer enrolls
again, its old serial is revoked as superseded, without a NATS restart: the agent restarts with
its new certificate anyway. Revoke first to cut off a computer whose key may be stolen.

The link between a computer and its agent is the host name, first label only, compared without
case. The agent creates its UUID after the enrollment and the certificate does not hold it.

When the certificate fields change with no agent, the CA is created again. The serials of the
computers are then void: the module clears them and drops the pending tokens.

`GET /enroll/ca.cer` is public: the admin browser needs the CA for remote assistance. The
Traefik route serves nothing else. A token sent there, by a command made before the enrollment
port existed, gets 404.

The enrollment port has a certificate signed by the OpenUEM CA for the host, in
`state/enroll`. `openuem-enroll.service` checks it before each start and issues a new one when
the host changed, the CA was created again, or less than 60 days are left.
`openuem-enroll-renew.timer` runs the same check each day and restarts `openuem-enroll.service`
only when it wrote a new certificate. `state/enroll` is not
in the backup: a restore or a clone issues it again. The commands carry the SHA-256 of the CA,
so they do not depend on Traefik, its certificate or Let's Encrypt.

The commands download `enroll.sh` and `enroll.ps1` from this repository, at the tag of the
release or the commit of the build. A branch moves and is deleted after the merge.

## Backup and restore

`module-dump-state` dumps the database before each Restic backup, and `module-cleanup-state`
removes the dump after it. A stopped database fails the backup instead of saving one without
data. A module never configured has no database and backs up without dump.

The restore loads the dump into a new `pgdata` volume with a temporary PostgreSQL container,
then runs configure-module with the restored settings. A backup with certificates and no dump
is refused: those agents would be lost.

Restore and clone keep the NATS port. When another instance of the node holds it, the module
does not start and logs a warning. A clone on the same node is also removed from the list of
units and timers the core enables, so it never fights the source for the port.

The RustDesk key pair is in the backup. A restore or a clone keeps its RustDesk block when it is
free, else it moves to the next free block.

A clone without route, because the source owns the host, is not locked by its agents: those
agents talk to the source.

## Actions

| Action | Purpose |
|---|---|
| `create-module` | generate the database password and the console JWT key |
| `configure-module` | validate, save, open the firewall, certificates, routes, start, apply |
| `get-configuration` | settings, agent count, lock and route state for the UI |
| `add-computer` | declare a computer, return its install commands |
| `list-computers` | computers with their state and the agent of the same host name |
| `reissue-computer` | new token and install commands for a computer |
| `revoke-computer` | revoke the certificate of a computer, restart NATS |
| `remove-computer` | revoke and forget a computer |
| `restore-module` | copy the settings, load the dump, configure |
| `clone-module` | configure, or stay stopped when the NATS port is taken |
| `destroy-module` | close the NATS, enrollment and RustDesk ports, release the user domain |

The steps of `configure-module`:

```mermaid
flowchart LR
    V["01-05<br/>validate host, port,<br/>settings, domain, lock"] --> S["10save"] --> F["20firewall"] --> C["30certificates"] --> O["70ocsp_route"] --> ST["80start_services"] --> AP["90apply"] --> R["95route"]
```

The console route comes last: a refused Let's Encrypt certificate fails the action only after
the services run.
