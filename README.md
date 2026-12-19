# ns8-openuem

[OpenUEM](https://openuem.eu) endpoint management for [NethServer 8](https://github.com/NethServer/ns8-core).
Inventory, software deployment, updates and remote assistance for Windows and Linux computers.
The module adds what a plain OpenUEM install lacks on NS8: one-line agent enrollment with a
short-lived token, single sign-on with an NS8 user domain, mail through the cluster smarthost,
and backup, restore and clone with the NS8 tools.

```mermaid
flowchart LR
    C["Computers<br/>openuem-agent"] -- "NATS TLS :4433<br/>client certificate" --> N
    C -- "http://host/ocsp<br/>https://host/enroll" --> T
    A[Admin browser] -- "https://host/" --> T["Traefik :443"]
    A -. "wss://computer:1443<br/>remote assistance" .-> C
    subgraph NS8["NS8 node"]
        T --> P
        subgraph P["rootless pod"]
            CON[Console] --- DB[(PostgreSQL)]
            N[NATS] --- W[Workers]
        end
    end
```

The admin console goes through Traefik. Agents connect straight to NATS on a public TCP port,
4433 by default, with a client certificate. Remote assistance with VNC goes from the admin
browser straight to the computer, never through NS8. Remote assistance with RustDesk goes
through the RustDesk server the module can run, on fixed ports below 20000.

## Documentation

- [Admin guide](docs/admin-guide.md): install, settings, single sign-on, enroll agents, backup
  and restore, troubleshooting.
- [Remote assistance](docs/remote-assistance.md): the RustDesk server of the module, or VNC on
  the computers with DNS and the CA the admin browser must trust.
- [Architecture](docs/architecture.md): network, containers, certificates, enrollment, actions.

## Quick start

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

The output of the command returns the instance name, for example `openuem1`. Then fill in the
Settings page, or:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Let's Encrypt needs a valid public domain name for `host`, pointing to the node. Set
`lets_encrypt` to `true` only then, or the certificate request fails.

Open the console at `https://<host>/` and sign in as `openuem` with the admin password.

Choose the host, the NATS port, the organization and the DNS domain of the computers before
the first agent. They are written in the agent certificates, so the module refuses to change
them while agents exist. Then open the Agents page, show the install commands and run them on
each computer. See [Enroll agents](docs/admin-guide.md#enroll-agents).

## Known limits

- Every agent shares the same certificate and key. A leaked enrollment command gives that key
  until its token expires, 24 hours at most.
- There is no enrollment script for macOS yet.
- Certificate login to the console is off. The local `openuem` account and single sign-on are
  the only ways in.
- Every member of the access group gets full control of every computer.
- Remote assistance needs the admin browser to reach port 1443 of the computer by name, and to
  trust the OpenUEM CA.
- The agent reports every 60 minutes. A change on a computer shows up at its next report.

## Testing

The Robot Framework tests in [tests/](tests/) run in CI on a fresh NS8 node. They install the
module, check that a configuration without host is refused, configure it, check that the
console and the database answer, create an agent enrollment, then remove the module.
