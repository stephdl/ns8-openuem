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
