# ns8-openuem

[English](README.md) · [Français](README.fr.md) · **Español** · [Italiano](README.it.md) · [Deutsch](README.de.md)

Gestión de equipos (endpoints) con [OpenUEM](https://openuem.eu) para [NethServer 8](https://github.com/NethServer/ns8-core).
Inventario, despliegue de software, actualizaciones y asistencia remota para equipos Windows y
Linux. El módulo añade lo que le falta en NS8 a una instalación normal de OpenUEM: registro de
agentes con una sola línea, con un token de un solo uso y un certificado para cada equipo,
inicio de sesión único con un dominio de usuarios de NS8, correo a través del smarthost del
clúster, y copia de seguridad, restauración y clonación con las herramientas de NS8.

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

La consola de administración pasa por Traefik. Los agentes se conectan directamente a NATS por
un puerto TCP público, 4433 por defecto, con un certificado de cliente. Los comandos de
instalación registran un equipo en un segundo puerto TCP público, 4434 por defecto, con TLS
firmado por la CA de OpenUEM: no dependen de Traefik ni de Let's Encrypt. La asistencia remota
con VNC va desde el navegador del administrador directamente al equipo, nunca a través de NS8.
La asistencia remota con RustDesk pasa por el servidor RustDesk que el módulo puede ejecutar, en
puertos fijos por debajo de 20000.

## Documentación

- [Guía del administrador](docs/es/admin-guide.md): instalación, ajustes, inicio de sesión único,
  registro de agentes, copia de seguridad y restauración, resolución de problemas.
- [Asistencia remota](docs/es/remote-assistance.md): el servidor RustDesk del módulo, o VNC en los
  equipos con el DNS y la CA en la que debe confiar el navegador del administrador.
- [Arquitectura](docs/es/architecture.md): red, contenedores, certificados, registro, acciones.

## Inicio rápido

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

La salida del comando devuelve el nombre de la instancia, por ejemplo `openuem1`. Después,
rellene la página Ajustes, o bien:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Let's Encrypt necesita que `host` sea un nombre de dominio público válido que apunte al nodo.
Ponga `lets_encrypt` a `true` solo en ese caso, o la solicitud del certificado fallará.

Abra la consola en `https://<host>/` e inicie sesión como `openuem` con la contraseña de
administrador.

Elija el host, el puerto NATS, la organización y el dominio DNS de los equipos antes del primer
agente. Se escriben en los certificados de los agentes, así que el módulo se niega a cambiarlos
mientras existan agentes. Después, abra la página Agentes, añada cada equipo y ejecute en él sus
comandos de instalación. Véase [Registrar agentes](docs/es/admin-guide.md#registrar-agentes).

## Limitaciones conocidas

- NATS da los mismos permisos a todos los certificados de agente. Un certificado robado puede
  actuar como cualquier agente hasta que usted lo revoque. Los permisos por agente requieren un
  cambio en el propio OpenUEM.
- El módulo vincula un equipo con su agente solo por el nombre de host. Un agente instalado en
  un equipo distinto del declarado aparece como un agente sin equipo.
- Los agentes registrados antes de los certificados por equipo conservan el certificado
  compartido. Aparecen como agentes sin equipo hasta que los añada y vuelva a ejecutar sus
  comandos.
- Revocar un equipo reinicia NATS: todos los agentes se vuelven a conectar en unos segundos.
- Todavía no hay script de registro para macOS.
- El inicio de sesión en la consola con certificado está desactivado. La cuenta local `openuem`
  y el inicio de sesión único son las únicas formas de entrar.
- Cada miembro del grupo de acceso tiene control total de todos los equipos.
- La asistencia remota necesita que el navegador del administrador llegue al puerto 1443 del
  equipo por su nombre, y que confíe en la CA de OpenUEM.
- El agente informa cada 60 minutos. Un cambio en un equipo aparece en su siguiente informe.

## Pruebas

Las pruebas de Robot Framework de [tests/](tests/) se ejecutan en la CI en un nodo NS8 nuevo.
Instalan el módulo, comprueban que se rechaza una configuración sin host, lo configuran,
comprueban que la consola y la base de datos responden, registran y revocan un equipo, y después
eliminan el módulo.

Las pruebas unitarias de la biblioteca Python están en [tests/unit/](tests/unit/). Se ejecutan
en contenedores y solo necesitan podman: `tests/unit/run.sh` las ejecuta con las versiones de
Python del núcleo de NS8, y la CI las ejecuta antes de construir las imágenes.

## Traducciones

La interfaz está traducida al inglés, francés, italiano, alemán, español, portugués, portugués
de Brasil y euskera, en `ui/public/i18n/<lang>/translation.json`. Este README y las páginas de
`docs/` están traducidos al francés, español, italiano y alemán, en `README.<lang>.md` y
`docs/<lang>/`.
