# Guía del administrador

[English](../admin-guide.md) · [Français](../fr/admin-guide.md) · **Español** · [Italiano](../it/admin-guide.md) · [Deutsch](../de/admin-guide.md)

Esta guía es para el administrador de NS8 que gestiona el módulo y registra los equipos. La
asistencia remota tiene su propia [guía](remote-assistance.md). El funcionamiento interno del
módulo se describe en [arquitectura](architecture.md).

Los ejemplos usan la instancia `openuem1`.

## Instalación

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

La salida del comando devuelve el nombre de la instancia, por ejemplo `openuem1`.

## Páginas del módulo

**Estado** muestra los servicios, el número de agentes registrados, un enlace a la consola, las
imágenes y los volúmenes.

**Agentes** muestra la dirección NATS de los agentes, la lista de equipos con sus comandos de
instalación para Linux y Windows, y el servidor ID, el servidor de relé y la clave de RustDesk
que hay que introducir en el cliente RustDesk del equipo del administrador. También enlaza al
certificado de la CA de OpenUEM, para la asistencia remota en el navegador.

**Ajustes** está dividido en secciones, cada una con su propio Guardar: Consola (host y Let's
Encrypt), Administrador (contraseña), inicio de sesión único, asistencia remota con RustDesk
(véase [asistencia remota](remote-assistance.md#rustdesk)), Notificaciones (dirección del
remitente) y Valores de los certificados (puerto NATS, organización, país y dominio DNS de los
equipos). Un Guardar cambia solo los valores de su propia sección. Las demás secciones conservan
lo que usted haya escrito.

El trabajo diario sobre los equipos se hace en la consola de OpenUEM, en `https://<host>/`.

## Primera configuración

En una instancia nueva, **Ajustes** muestra solo Consola, Valores de los certificados y
Administrador, con un único Guardar. Inicio de sesión único, RustDesk y Notificaciones aparecen
después de guardar por primera vez. Un aviso indica que el host, el puerto NATS, la
organización, el país y el dominio DNS de los equipos no se pueden cambiar una vez registrado un
equipo, así que elíjalos con cuidado.

Desde la línea de comandos, envíe al menos `host`, `admin_password`, `org_name` y
`org_country`:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Las llamadas posteriores envían solo los campos que se quieren cambiar. Una petición sin `host`
conserva el guardado.

Let's Encrypt necesita que `host` sea un nombre de dominio público válido que apunte al nodo.
Ponga `lets_encrypt` a `true` solo en ese caso, o la solicitud del certificado fallará. Sin él,
Traefik sirve un certificado autofirmado. El registro no depende de él: tiene su propio puerto y
certificado, véase [Registrar agentes](#registrar-agentes).

La contraseña de administrador es la contraseña de la cuenta local `openuem` de la consola.
Necesita de 12 a 64 caracteres, con una letra mayúscula, una letra minúscula, un dígito y uno de
`. , _ + : @ % ^ = ~ -`. No se permite ningún otro símbolo. Si se deja vacía, se conserva la
actual.

### Campos escritos en los certificados

El primer guardado crea la CA de OpenUEM y los certificados de todos los servicios y de los
agentes. En ellos se escriben estos campos:

| Campo | Valor predeterminado | Se usa para |
|---|---|---|
| `host` | ninguno | consola, nombre del servidor NATS, URL de OCSP `http://<host>/ocsp` |
| `nats_port` | 4433, o el siguiente puerto libre | puerto público al que se conectan los agentes |
| `org_name` | `OpenUEM` | organización de los certificados |
| `org_country` | ninguno | dos letras mayúsculas, por ejemplo `FR` |
| `org_province`, `org_locality`, `org_address` | vacío | resto del sujeto del certificado |
| `agents_domain` | el host sin su primera etiqueta | nombre de cada equipo para la asistencia remota |

Los campos de la organización rechazan `, " ' \ = + < > ; #`: van a la lista de autorización de
NATS.

Elíjalos antes del primer agente. Mientras haya agentes registrados, el módulo se niega a
cambiarlos, ya que todos los agentes perderían la conexión. En ese caso, Ajustes los muestra
bloqueados. Antes del primer agente, un cambio vuelve a crear todos los certificados.

El puerto NATS debe estar fuera del rango del asignador de puertos de NS8, de 20000 a 45000, y
no estar en uso por otro módulo o proceso del nodo. El módulo lo abre en el cortafuegos.

### Cortafuegos

Los equipos acceden a dos puertos TCP del nodo: el puerto NATS y el puerto de registro. El
módulo abre ambos en el cortafuegos. El puerto de registro lo elige el módulo, a partir de 4434,
y no se muestra en Ajustes. Léalo en el entorno de la instancia, o en el `--port` de un comando de
instalación:

```sh
runagent -m openuem1 env | grep ENROLL_PORT
```

Una red que solo permite salir por el puerto 443 bloquea el registro. Abra el puerto de registro
hacia el nodo.

### Inicio de sesión único

Elija en Ajustes un dominio de usuarios de NS8 y un grupo de acceso. Solo los miembros de ese
grupo pueden iniciar sesión, y cada uno de ellos obtiene el control total de todos los equipos.
El grupo es obligatorio: sin él, todos los usuarios del dominio obtendrían ese control.

```sh
api-cli run module/openuem1/configure-module --data '{"user_domain": "example.org", "access_group": "uem-admins"}'
```

La consola muestra entonces un botón de inicio de sesión único junto al inicio de sesión local.
Pasa por Dex en `https://<host>/dex`, que comprueba el usuario y el grupo en el dominio de
usuarios. En el primer inicio de sesión se crea una cuenta en OpenUEM.

La cuenta local `openuem` sigue funcionando. Si se elimina el dominio de usuarios, el inicio de
sesión único se desactiva y solo queda la cuenta local. Envíe un `user_domain` vacío para
desactivarlo.

### Correo

OpenUEM envía sus notificaciones a través del smarthost del clúster. El módulo copia los ajustes
del smarthost en OpenUEM en cada guardado y cada vez que cambia el smarthost. Sin un smarthost,
no sale ningún correo y Ajustes muestra un aviso.

El remitente es `noreply@<host>`, salvo que se defina `mail_from`.

## Registrar agentes

Abra la página **Agentes** y pulse **Añadir equipo**. Indique el nombre de host del equipo y una
descripción opcional. El módulo muestra los comandos de instalación una sola vez. Contienen un
token que funciona una vez y caduca a las 24 horas.

En el registro, el módulo firma un certificado nuevo solo para este equipo. El token queda
entonces gastado. No guarde los comandos en un script, una incidencia o un chat: quien los
ejecute primero obtiene el certificado.

La página vincula un equipo con su agente por el nombre de host. Use el nombre del que informa
el equipo, corto o completo: solo se compara la primera etiqueta.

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

Ejecute el comando en un shell como root. El script instala el paquete deb o rpm
`openuem-agent`, con EPEL en Enterprise Linux. Escribe los certificados en
`/etc/openuem-agent/certificates`, configura el servidor NATS, el puerto 1443 del proxy VNC y el
puerto 2022 de SFTP, y abre ambos puertos en firewalld o ufw.

### Windows

Ejecute el comando en PowerShell como administrador. El script descarga el instalador del agente
y lo ejecuta con los certificados y los mismos puertos.

### Puerto y certificado de registro

El registro no pasa por Traefik. Los equipos llegan a él con TLS en el puerto de registro, véase
[Cortafuegos](#cortafuegos). Su certificado está firmado por la CA de OpenUEM para el host. El
módulo lo vuelve a emitir cuando cambia el host y después de una restauración o una clonación. El
certificado dura 825 días. Una comprobación diaria lo renueva cuando quedan menos de 60 días y
después reinicia el servicio de registro. Cada arranque del servicio ejecuta la misma
comprobación. Para renovarlo de inmediato, ejecute:

```sh
runagent -m openuem1 systemctl --user restart openuem-enroll
```

El comando lleva la huella SHA-256 de la CA de OpenUEM. El script descarga la CA desde el puerto
de registro, comprueba la huella y después confía solo en esa CA. Let's Encrypt, un reinicio o
una reinstalación de Traefik no cambian nada: los comandos siguen funcionando hasta que caduca el
token.

El script se detiene antes de instalar nada cuando:

- la CA no coincide con el comando: "the CA of host:port does not match the install command"
  (la CA de host:port no coincide con el comando de instalación). El comando lo generó otra
  instancia, o los certificados se crearon de nuevo;
- el certificado del servidor no es válido para el host o no está firmado por la CA: "the
  certificate of host:port is not valid for host or not signed by the OpenUEM CA" (el
  certificado de host:port no es válido para el host o no está firmado por la CA de OpenUEM). El
  nombre de host del comando lleva a otro servidor;
- el puerto no responde: "port N of host is not reachable, check the firewall" (no se puede
  acceder al puerto N del host, compruebe el cortafuegos).

Los comandos mostrados antes de la actualización que llevó el registro a su propio puerto ya no
funcionan: obtienen "the token was refused" (el token se ha rechazado). Cree comandos nuevos con
**Nuevos comandos de instalación** en el menú del equipo.

### Gestionar los equipos

Cada equipo tiene un estado. **Esperando la instalación** significa que el token todavía no se ha
usado. **Inscrito** significa que el equipo tiene su certificado. **Token caducado** significa
que el token no se usó a tiempo. **Revocado** significa que el certificado ya no funciona.

El menú de un equipo ofrece tres acciones:

- **Nuevos comandos de instalación** crea un token nuevo. Úselo cuando el token haya caducado,
  los comandos se hayan perdido o el equipo se haya instalado de nuevo. El certificado actual
  sigue siendo válido hasta que el equipo se registra con el token nuevo, y entonces se revoca.
- **Revocar** revoca el certificado de inmediato. El módulo reinicia NATS, así que se corta el
  agente de este equipo y todos los demás agentes se vuelven a conectar en unos segundos.
- **Eliminar** revoca el certificado y quita el equipo de la lista. El agente permanece en la
  consola de OpenUEM: bórrelo también allí.

### Agentes registrados con el certificado compartido

Las versiones antiguas del módulo daban a todos los agentes el mismo certificado. Estos agentes
siguen funcionando. La página Agentes los lista como agentes sin equipo. Para dar a uno su propio
certificado, añada un equipo con el mismo nombre de host y ejecute en él sus comandos. El script
sustituye el certificado y reinicia el agente.

### Admitir el agente

Cada agente nuevo aparece en la consola, página Agentes. Abra su menú `...` y pulse Admitir. La
admisión envía al agente el certificado que cifra VNC. Sin él, la asistencia remota permanece
desactivada. El agente informa cada 60 minutos: reinícielo para ver el cambio de inmediato.

## Copia de seguridad, restauración y clonación

La copia de seguridad del módulo contiene los secretos, los certificados, la clave de RustDesk y
un volcado de la base de datos de OpenUEM. El volcado se genera en cada copia de seguridad y se
elimina después. El módulo debe estar en ejecución durante la copia de seguridad, o esta falla.

La lista de equipos está en la copia de seguridad, con el número de serie de cada certificado.
Los tokens de registro no están en la copia de seguridad y no se clonan. Una instancia
restaurada o clonada nunca acepta un token del origen: cree comandos nuevos para los equipos que
todavía esperan la instalación. El puerto de registro se vuelve a elegir en el nodo de destino y
puede cambiar, lo que no rompe nada porque los comandos antiguos quedan anulados de todos modos.

Una restauración o una clonación es una copia completa: mismo host, mismos certificados, misma
base de datos. La copia lista los equipos del origen, y su base de datos contiene los mismos
agentes.

### Restauración

Use una restauración después de un fallo, con el mismo host. Una restauración recupera los
certificados y la base de datos. Los agentes se vuelven a conectar cuando el nombre de host
lleva al nuevo nodo y el puerto NATS está abierto allí. El puerto NATS sigue siendo el mismo.

Si otra instancia del mismo nodo ocupa ese puerto NATS, la instancia restaurada no arranca.
Elimine la otra instancia y después guarde los Ajustes de la restaurada.

### Clonación

Use una clonación para trasladar la instancia a otro nodo, con el mismo host. El clon arranca de
inmediato en el nodo de destino. Elimine el origen y dirija el nombre de host al nodo de destino:
los agentes lo siguen, ya que los certificados y el puerto NATS son los mismos. Vuelva a crear en
el clon los comandos de instalación para los equipos que todavía esperan la instalación.

En el mismo nodo, el origen ocupa el puerto NATS y el clon permanece detenido. Elimine el origen
y después guarde los Ajustes del clon para arrancarlo.

### Una copia con otro host

El host, la organización, el puerto NATS y el dominio de los equipos están bloqueados mientras la
base de datos de la copia contiene agentes registrados. Los agentes del origen cuentan, así que
una instancia restaurada o clonada rechaza un host nuevo con el mismo error que el origen.

El bloqueo no se aplica a un clon en el mismo nodo mientras el origen sigue en ejecución: el clon
no tiene ruta y el host lleva al origen. Guarde los Ajustes de ese clon con un host nuevo y un
puerto NATS libre. En otro nodo, y después de una restauración, el bloqueo sí se aplica.
Eliminar o revocar un equipo no lo desbloquea: esas acciones cambian la lista de equipos de NS8 y
la lista de revocación, no los agentes de la base de datos. Ninguna acción del módulo vacía esa
tabla. Para ejecutar una instancia separada con otro host, instale en su lugar una instancia
nueva.

Un host nuevo, o cualquier otro campo bloqueado, crea en la copia una CA nueva y certificados
nuevos. Los agentes del origen no confían en esa CA y se quedan con el origen. Un equipo
registrado en la copia antes del cambio debe registrarse de nuevo con comandos de instalación
nuevos.

Una restauración, una clonación y un traslado desactivan Let's Encrypt, porque el DNS puede
seguir apuntando al nodo antiguo. Actívelo de nuevo en Ajustes cuando el nombre de host apunte
al nuevo.

## Actualización

Una actualización reinicia todos los contenedores y vuelve a aplicar los ajustes, por si la
consola ha cambiado el esquema de su base de datos.

La primera actualización con el puerto de registro lo elige, lo abre en el cortafuegos y arranca
en él el servidor de registro, sin necesidad de volver a guardar los Ajustes. Los agentes
registrados siguen funcionando.

## Desinstalación

```sh
remove-module --no-preserve openuem1
```

El módulo cierra los puertos de NATS, de registro y de RustDesk y libera el dominio de usuarios.
Los agentes permanecen instalados en los equipos e intentan volver a conectarse. Elimínelos de
los equipos a mano.

## Resolución de problemas

El agente informa cada 60 minutos. Reinícielo para forzar un informe después de un cambio.

### En el nodo NS8

Liste los agentes y lo que han comunicado:

```sh
runagent -m openuem1 podman exec postgres-app psql -U openuem -d openuem -Atc \
    "select hostname, agent_status, certificate_ready, vnc, vnc_proxy_port, sftp_port, ip from agents"
```

`certificate_ready` permanece en `f` hasta que el agente se admite y envía un informe nuevo.

Compruebe los servicios y la configuración:

```sh
runagent -m openuem1 systemctl --user list-units --all "*.service"
api-cli run module/openuem1/get-configuration
```

Lea los registros de la instancia:

```sh
journalctl _UID=$(id -u openuem1) --since -1h | grep -iE "error|cert"
```

Compruebe el puerto de registro desde un equipo. Descargue la CA y después envíe un token falso
con esa CA como única confianza. Debe obtener 404:

```sh
curl -sk -o ca.cer https://<host>:<port>/ca.cer
curl -s --cacert ca.cer -o /dev/null -w "%{http_code}\n" https://<host>:<port>/AAAAAAAAAAAAAAAAAAAAAAAA
```

`000` con un error de certificado significa que el nombre de host no coincide con el certificado.
Un tiempo de espera agotado significa que el puerto está cerrado entre el equipo y el nodo.

Compruebe que la consola llega al puerto SFTP de un agente:

```sh
runagent -m openuem1 podman exec postgres-app bash -c "timeout 5 bash -c '</dev/tcp/<agent ip>/2022' && echo ok"
```

### En un equipo Linux

```sh
systemctl status openuem-agent openuem-agent-updater
journalctl -u openuem-agent --since -1h
ls /etc/openuem-agent/certificates
grep -E "NATSServers|VNCProxyPort|SFTPPort" /etc/openuem-agent/openuem.ini
ss -ltnp | grep openuem-agent
firewall-cmd --list-ports
systemctl restart openuem-agent
```

`server.cer` y `server.key` aparecen en `certificates/` después de la admisión.
El proxy VNC escucha en el 1443 solo mientras hay una sesión abierta. SFTP escucha en el 2022
todo el tiempo.

Si el agente falla con `status=216/GROUP`, falta el grupo. El RPM no lo crea:

```sh
groupadd -r openuem-agent
chgrp -R openuem-agent /etc/openuem-agent
systemctl restart openuem-agent openuem-agent-updater
```

### En un equipo Windows

Ejecute PowerShell como administrador. Sin ello, la carpeta de certificados y el servicio
devuelven acceso denegado.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

Si el registro falla con "the underlying connection was closed" (se ha cerrado la conexión
subyacente), el comando descarga un `enroll.ps1` antiguo. Actualice la instancia y vuelva a
mostrar los comandos.

Los problemas de asistencia remota se tratan en su [guía](remote-assistance.md#resolución-de-problemas).
