# ns8-openuem

**English** · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · [Deutsch](README.de.md)

[OpenUEM](https://openuem.eu) endpoint management for [NethServer 8](https://github.com/NethServer/ns8-core).
Inventory, software deployment, updates and remote assistance for Windows and Linux computers.
The module adds what a plain OpenUEM install lacks on NS8: one-line agent enrollment with a
single use token and a certificate for each computer, single sign-on with an NS8 user domain, mail through the cluster smarthost,
and backup, restore and clone with the NS8 tools.

```mermaid
flowchart LR
    C["Computers<br/>openuem-agent"] -- "NATS TLS :4433<br/>client certificate" --> N
    C -- "enrollment TLS :4434" --> E
    C -- "http://host/ocsp" --> T
    A[Admin browser] -- "https://host/" --> T["Traefik :443"]
    A -. "wss://computer:1443<br/>remote assistance" .-> C
    subgraph NS8["NS8 node"]
        T --> P
        E[Enrollment server]
        subgraph P["rootless pod"]
            CON[Console] --- DB[(PostgreSQL)]
            N[NATS] --- W[Workers]
        end
    end
```

The admin console goes through Traefik. Agents connect straight to NATS on a public TCP port,
4433 by default, with a client certificate. The install commands enroll a computer on a second
public TCP port, 4434 by default, with TLS signed by the OpenUEM CA: they do not depend on
Traefik or Let's Encrypt. Remote assistance with VNC goes from the admin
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
them while agents exist. Then open the Agents page, add each computer and run its install
commands on it. See [Enroll agents](docs/admin-guide.md#enroll-agents).

## Known limits

- NATS gives the same permissions to every agent certificate. A stolen certificate can act as
  any agent until you revoke it. Per agent permissions need a change in OpenUEM itself.
- The module links a computer to its agent by host name only. An agent installed on another
  computer than the declared one shows up as an agent with no computer.
- Agents enrolled before per computer certificates keep the shared certificate. They show up as
  agents with no computer until you add them and run their commands again.
- Revoking a computer restarts NATS: every agent reconnects within a few seconds.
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
console and the database answer, enroll and revoke a computer, then remove the module.

The unit tests of the Python library are in [tests/unit/](tests/unit/). They run in containers
and need only podman: `tests/unit/run.sh` runs them with the Python versions of the NS8 core, and
CI runs them before it builds the images.

## Translations

The UI is translated into English, French, Italian, German, Spanish, Portuguese, Brazilian
Portuguese and Basque, in `ui/public/i18n/<lang>/translation.json`. This README and the pages
of `docs/` are translated into French, Spanish, Italian and German, in `README.<lang>.md` and
`docs/<lang>/`.
