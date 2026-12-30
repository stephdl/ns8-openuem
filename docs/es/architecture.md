# Arquitectura

[English](../architecture.md) · [Français](../fr/architecture.md) · **Español** · [Italiano](../it/architecture.md) · [Deutsch](../de/architecture.md)

Cómo funciona ns8-openuem por dentro. Para el uso diario del módulo, consulte la
[guía del administrador](admin-guide.md).

## Red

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

El módulo pide a NS8 cuatro puertos TCP locales, en este orden: consola, OCSP, Dex y registro.
Escuchan solo en 127.0.0.1, y Traefik enruta hacia ellos:

| Ruta | Destino | Notas |
|---|---|---|
| `https://<host>/` | consola | HTTPS con un certificado de la CA de OpenUEM, Traefik omite la comprobación |
| `https://<host>/dex` | Dex | solo cuando el inicio de sesión único está activado |
| `https://<host>/enroll` | servidor de registro | se quita el prefijo, sirve solo `ca.cer` |
| `http://<host>/ocsp` | respondedor OCSP | HTTP sin cifrar, como todo respondedor OCSP |

NATS es el único puerto público del pod cuando RustDesk está desactivado. Es un ajuste del
módulo, 4433 por defecto, y no se toma del asignador de NS8. El puerto NATS de una segunda
instancia en el nodo empieza en el siguiente puerto libre. El puerto debe quedar fuera del rango
del asignador, de 20000 a 45000.

El servidor de registro, fuera del pod, tiene su propio puerto TCP público, ENROLL_PORT. Se
elige de la misma forma, a partir de 4434, y no se muestra en Ajustes. configure-module lo cambia
cuando está ocupado por otra instancia de OpenUEM, por el puerto NATS o por el bloque de
RustDesk: el administrador nunca recibe un error por él. Una restauración no lo copia, así que el
nodo de destino lo vuelve a elegir. El servicio de cortafuegos de la instancia abre el puerto
NATS, el puerto de registro y el bloque de RustDesk.

Cuando RustDesk está activado, el pod publica además el bloque de RustDesk: de P-1 a P+3 en TCP
y P en UDP, 11116 por defecto. El asignador de NS8 no puede proporcionarlo: hbbs necesita un
puerto UDP con el mismo número que su puerto TCP principal, y el asignador entrega los puertos
TCP y UDP por separado. El bloque queda por debajo de 20000. configure-module rechaza un bloque
en el que un puerto esté en uso por otra instancia de OpenUEM, por el puerto NATS o por
cualquier proceso del nodo, y propone el siguiente libre. Los puertos se publican al crear el
pod: activar o desactivar RustDesk, o un nuevo puerto base, vuelve a crear el pod.

NATS comprueba el estado OCSP de cada certificado de cliente en `http://<host>/ocsp`. Dentro del
pod el nombre de host lleva a Dex, así que NATS pasa por el Traefik del nodo como proxy HTTP, al
que llega en `cluster-localnode`. La acción de configuración espera la ruta OCSP antes de
arrancar los servicios: hasta que existe, NATS rechaza a todos los clientes.

El pod usa la red pasta predeterminada, así que NATS registra la dirección real de los agentes.
A los servicios del nodo, ldapproxy, el smarthost y Traefik, se llega en `cluster-localnode`.

## Contenedores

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

Todas las unidades están ligadas a `openuem.service`. Cada unidad espera a la que necesita:
PostgreSQL debe aceptar conexiones, y el respondedor OCSP debe responder a su comprobación de
estado antes de que arranque NATS.

`openuem-certs` ejecuta el script `create-certs.sh` de la imagen de cert-manager. Crea solo los
certificados que faltan y después escribe la configuración de NATS. El inicio de sesión con
certificado está desactivado, así que nunca crea el certificado de administrador. Añade
`ocsp_cache: { type: none }` a la configuración de NATS: por defecto NATS conserva cada respuesta
OCSP durante un día, así que un certificado revocado seguiría conectándose.

El worker de cert-manager usa la clave de la CA para firmar el certificado VNC de cada agente
admitido. El servidor de registro la usa mediante un contenedor cert-manager de corta duración
para firmar los certificados de los agentes.

`openuem-restart` arranca el pod, o reinicia todas las unidades cuando ha cambiado un valor que
las unidades leen. systemd no reinicia por sí solo los hijos del pod, así que el script los
enumera todos.

## Estado del módulo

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

Los ajustes no secretos están en `state/environment`, que leen las unidades de systemd. La base
de datos, NATS JetStream y Dex guardan sus datos en volúmenes de podman: `pgdata`, `jetstream` y
`dex-data`. Solo la base de datos entra en la copia de seguridad, como volcado.

`openuem-apply-config` escribe los ajustes de NS8 en la base de datos de OpenUEM. Espera a la
consola, que crea sus tablas y la cuenta `openuem` en el primer arranque. Después desactiva el
inicio de sesión con certificado y el autorregistro, define la contraseña de administrador como
hash argon2id, copia el smarthost, escribe el servidor RustDesk en la fila global de `rustdesks`
y configura el inicio de sesión único. Se ejecuta bajo un bloqueo: configure-module, la
actualización y los dos eventos pueden llamarlo al mismo tiempo.

## Certificados

`certs-signature.json` guarda el host y los campos de la organización escritos en los
certificados. En cada configuración, un cambio de estos campos sin ningún agente elimina todos
los certificados: `openuem-certs` los vuelve a crear en el siguiente arranque. Con agentes, la
validación rechaza el cambio. El puerto NATS y el dominio DNS de los equipos se bloquean de la
misma forma.

El módulo cuenta los agentes en la base de datos. Cuando la base de datos no responde, el número
es desconocido y el cambio también se rechaza: un número erróneo eliminaría la CA de agentes
registrados.

Dex recibe su propio certificado autofirmado para el host. Dentro del pod el nombre de host lleva
a 127.0.0.2, donde Dex responde en el 443. La consola confía en ese certificado y llega al emisor
sin Let's Encrypt.

## Registro

Cada equipo recibe su propio certificado de agente, firmado en el registro. El administrador
declara primero el equipo. Sus comandos de instalación contienen un token de un solo uso, no un
certificado.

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

NATS asocia un cliente con sus permisos según el sujeto del certificado. Todos los certificados
de agente tienen el sujeto `CN=OpenUEM Agent,OU=agent,...`, así que reciben los permisos de
agente. El agente en sí no lee su certificado: solo carga `agent.cer` y `agent.key`.

El token se gasta antes de la firma, así que dos peticiones con el mismo token no pueden obtener
ambas un certificado. Cuando la firma falla, por ejemplo con el pod detenido, el servidor
responde 503 y devuelve el token. La firma tarda unos dos segundos.

`computers.json` contiene los equipos y el número de serie de su certificado actual. Se incluye
en la copia de seguridad, ya que los números de serie coinciden con la tabla `certificates` de la
base de datos. La tabla de tokens, `secrets/enroll-tokens.json`, contiene solo resúmenes SHA-256
de los tokens y el equipo al que pertenece cada uno. Queda fuera de la copia de seguridad y del
clon. Una sola respuesta, 404, cubre todos los tokens rechazados. El servidor registra la
dirección del cliente y el estado, nunca la ruta, ya que contiene el token.

El núcleo conserva la salida de las tareas en Redis durante horas. La interfaz envía una clave
pública con `add-computer` y `reissue-computer`, y los comandos vuelven cifrados para el
navegador, con RSA-OAEP envolviendo una clave AES-GCM. Sin clave, como con `api-cli`, la salida
va en claro.

### Revocación

`revoke-computer` y `remove-computer` añaden el número de serie a la tabla `revocations`. El
respondedor OCSP lee esa tabla, y NATS le consulta en cada conexión. NATS comprueba un
certificado solo cuando el cliente se conecta, así que la acción reinicia después únicamente
`nats-app`, con `--job-mode=ignore-dependencies`: un reinicio normal sube por el `Requires=` de
`openuem.service` y reinicia todo el pod. Los demás agentes se vuelven a conectar de inmediato.

`reissue-computer` genera un token nuevo y conserva el certificado actual. Cuando el equipo se
registra de nuevo, su número de serie anterior se revoca como sustituido, sin reiniciar NATS: el
agente se reinicia de todos modos con su certificado nuevo. Revoque primero para cortar el acceso a
un equipo cuya clave pueda haber sido robada.

El vínculo entre un equipo y su agente es el nombre de host, solo la primera etiqueta, comparado
sin distinguir mayúsculas y minúsculas. El agente crea su UUID después del registro y el
certificado no lo contiene.

Cuando los campos de los certificados cambian sin ningún agente, la CA se crea de nuevo. Los
números de serie de los equipos quedan entonces anulados: el módulo los borra y descarta los
tokens pendientes.

`GET /enroll/ca.cer` es público: el navegador del administrador necesita la CA para la
asistencia remota. La ruta de Traefik no sirve nada más. Un token enviado allí, por un comando
generado antes de que existiera el puerto de registro, obtiene 404.

El puerto de registro tiene un certificado firmado por la CA de OpenUEM para el host, en
`state/enroll`. `openuem-enroll.service` lo comprueba antes de cada arranque y emite uno nuevo
cuando ha cambiado el host, la CA se ha creado de nuevo o quedan menos de 60 días.
`openuem-enroll-renew.timer` ejecuta la misma comprobación cada día y reinicia
`openuem-enroll.service` solo cuando ha escrito un certificado nuevo. `state/enroll` no está en
la copia de seguridad: una restauración o una clonación lo emite de nuevo. Los comandos llevan el
SHA-256 de la CA, así que no dependen de Traefik, de su certificado ni de Let's Encrypt.

Los comandos descargan `enroll.sh` y `enroll.ps1` de este repositorio, en la etiqueta de la
versión o en el commit de la compilación. Una rama se mueve y se borra después de la fusión.

## Copia de seguridad y restauración

`module-dump-state` vuelca la base de datos antes de cada copia de seguridad de Restic, y
`module-cleanup-state` elimina el volcado después. Una base de datos detenida hace fallar la
copia de seguridad en lugar de guardar una sin datos. Un módulo que nunca se ha configurado no
tiene base de datos y se copia sin volcado.

La restauración carga el volcado en un volumen `pgdata` nuevo con un contenedor PostgreSQL
temporal, y después ejecuta configure-module con los ajustes restaurados. Una copia de seguridad
con certificados y sin volcado se rechaza: esos agentes se perderían.

La restauración y la clonación conservan el puerto NATS. Cuando otra instancia del nodo lo
ocupa, el módulo no arranca y registra un aviso. Un clon en el mismo nodo también se elimina de
la lista de unidades y temporizadores que el núcleo activa, así nunca disputa el puerto al
origen.

El par de claves de RustDesk está en la copia de seguridad. Una restauración o una clonación
conserva su bloque de RustDesk cuando está libre, y si no, pasa al siguiente bloque libre.

Un clon sin ruta, porque el origen es el propietario del host, no queda bloqueado por sus
agentes: esos agentes hablan con el origen.

## Acciones

| Acción | Finalidad |
|---|---|
| `create-module` | generar la contraseña de la base de datos y la clave JWT de la consola |
| `configure-module` | validar, guardar, abrir el cortafuegos, certificados, rutas, arrancar, aplicar |
| `get-configuration` | ajustes, número de agentes, estado del bloqueo y de la ruta para la interfaz |
| `add-computer` | declarar un equipo y devolver sus comandos de instalación |
| `list-computers` | equipos con su estado y el agente con el mismo nombre de host |
| `reissue-computer` | token y comandos de instalación nuevos para un equipo |
| `revoke-computer` | revocar el certificado de un equipo y reiniciar NATS |
| `remove-computer` | revocar y olvidar un equipo |
| `restore-module` | copiar los ajustes, cargar el volcado, configurar |
| `clone-module` | configurar, o permanecer detenido cuando el puerto NATS está ocupado |
| `destroy-module` | cerrar los puertos de NATS, de registro y de RustDesk, y liberar el dominio de usuarios |

Los pasos de `configure-module`:

```mermaid
flowchart LR
    V["01-05<br/>validate host, port,<br/>settings, domain, lock"] --> S["10save"] --> F["20firewall"] --> C["30certificates"] --> O["70ocsp_route"] --> ST["80start_services"] --> AP["90apply"] --> R["95route"]
```

La ruta de la consola va al final: un certificado Let's Encrypt rechazado hace fallar la acción
solo después de que los servicios estén en ejecución.
