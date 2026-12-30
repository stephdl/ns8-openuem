# Asistencia remota

[English](../remote-assistance.md) · [Français](../fr/remote-assistance.md) · **Español** · [Italiano](../it/remote-assistance.md) · [Deutsch](../de/remote-assistance.md)

OpenUEM ofrece dos formas de abrir la pantalla de un equipo. RustDesk es la más sencilla con
este módulo: sin certificado que importar, sin nombre DNS por equipo y sin ningún puerto de
entrada en los equipos. VNC necesita las tres cosas.

## RustDesk

El módulo puede ejecutar un servidor ID y de relé de RustDesk. Active Servidor RustDesk en
Ajustes, en su propia sección, y guarde. El módulo escribe la dirección del servidor y su clave
en los ajustes globales de RustDesk de la consola. El administrador no escribe nada en la
consola.

```mermaid
flowchart LR
    A["Admin computer<br/>RustDesk client"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    C["Computer<br/>RustDesk client<br/>openuem-agent"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    subgraph NS8
        S["rustdesk-app<br/>hbbs and hbbr"]
    end
```

El servidor usa un bloque de puertos fijos en torno a un puerto base P, 11116 por defecto. hbbs
escucha en P-1, P y P+2 en TCP y en P en UDP. hbbr escucha en P+1 y P+3. El nodo los abre todos
en el cortafuegos. P+2 y P+3 son los puertos WebSocket, sin uso por ahora.

El bloque queda por debajo de 20000, fuera del rango del asignador de puertos de NS8. La primera
vez, el módulo toma el primer bloque libre a partir de 11116, en saltos de 5. El guardado se
rechaza cuando un puerto del bloque está en uso en el nodo, por ejemplo por otra instancia de
OpenUEM o por ns8-rustdesk, y el error propone el siguiente bloque libre. El puerto base se puede
cambiar en cualquier momento: la consola envía la dirección del servidor al equipo en cada
sesión.

Instale el cliente RustDesk:

- en cada equipo. Cuando RustDesk está activado, los comandos de registro de la página Agentes lo
  instalan junto con el agente (`--rustdesk` para Linux, `-RustDesk` para Windows). El agente
  configura RustDesk, pero no lo instala.
- una vez en el equipo del administrador, desde <https://rustdesk.com/download>. El enlace de la
  consola le proporciona el servidor y la clave. También puede introducir el servidor ID, el
  servidor de relé y la clave que se muestran en la página Agentes, en Settings, Network,
  ID/Relay server (ajustes, red, servidor ID/relé) del cliente.

Los equipos y el equipo del administrador deben llegar a los puertos TCP y UDP del bloque. Una
red que solo permite salir por los puertos 80 y 443 bloquea RustDesk.

La consola 0.12.0 pone la clave en el enlace `rustdesk://` sin escaparla, y el cliente lee un
`+` como un espacio ([open-uem/openuem-console#508](https://github.com/open-uem/openuem-console/issues/508)).
El módulo crea una clave sin `+` para evitarlo. La clave está en la copia de seguridad.

Desactivar RustDesk detiene el servidor, cierra los puertos y elimina los ajustes globales de
RustDesk que escribió el módulo. Un ajuste de RustDesk guardado para un tenant en la consola
tiene prioridad sobre el global.

## VNC

El navegador del administrador se conecta directamente con el agente mediante VNC. NS8 no está en
el camino.

```mermaid
flowchart LR
    B[Admin browser] -- "https://host/<br/>console" --> NS8["NS8<br/>OpenUEM console"]
    B -- "wss://computer.domain:1443/ws<br/>certificate of the OpenUEM CA" --> P
    NS8 -- "SFTP :2022" --> P
    subgraph PC[Computer]
        P["openuem-agent<br/>VNC proxy"] --> V["VNC server<br/>x11vnc, TightVNC"]
    end
```

Deben cumplirse cuatro condiciones:

1. El agente está admitido en la consola, así que tiene el certificado que cifra VNC.
2. Hay un servidor VNC instalado en el equipo.
3. `<computer>.<DNS domain>` se resuelve desde el equipo del administrador, y el puerto 1443 del
   equipo está abierto.
4. El navegador del administrador confía en la CA de OpenUEM.

## Dominio DNS de los equipos

La consola abre `<computer>.<DNS domain>`. El dominio DNS es un ajuste del módulo, en Ajustes,
en la sección Valores de los certificados. Si está vacío, es el host de la consola sin su primera
etiqueta: `uem.example.org` da `example.org`.

El nombre también se escribe en el certificado del agente en la admisión. Después de un cambio,
vuelva a generar en la consola los certificados de los agentes admitidos. El módulo rechaza el
cambio mientras haya agentes registrados.

Un equipo Linux puede comunicar su nombre completo, por ejemplo `PC1.EXAMPLE.ORG`. La consola
añade entonces otra vez el dominio DNS y abre `pc1.example.org.example.org`. Dé al equipo un
nombre de host corto, o añada ese nombre al DNS.

Un registro DNS comodín, como `*.example.org`, responde con la misma dirección para todos los
equipos. Añada un registro por equipo, o una línea en `/etc/hosts` en el equipo del
administrador.

## Servidor VNC

### Linux

El paquete del agente instala x11vnc. Debe haber una sesión gráfica abierta en el equipo.

### Windows

El agente funciona con TightVNC, UltraVNC o TigerVNC winvnc. OpenUEM recomienda TightVNC, solo
el servidor, no como servicio:

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` con `/quiet` no muestra nada, ni siquiera cuando falta el archivo: compruebe el código
de salida. El valor 0 significa que se ha instalado. El agente comunica el servidor VNC en su siguiente informe, de
ahí el reinicio.

## Confiar en la CA de OpenUEM

El navegador abre el proxy VNC a través de un websocket. Un websocket no muestra ningún aviso de
certificado: cuando el navegador no confía en el certificado del equipo, corta la conexión sin
decir nada.

La forma rápida: abra `https://<computer>.<DNS domain>:1443/` una vez y acepte el certificado. El
navegador reutiliza esa excepción para el websocket. Se pierde cuando el navegador se reinicia, y
se necesita para cada equipo.

La forma duradera: importe la CA de OpenUEM una vez. Está en la página Agentes, y en
`https://<host>/enroll/ca.cer`.

En Linux, Chrome lee el almacén de CA de usuario de NSS (`certutil` está en `nss-tools` o
`libnss3-tools`):

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox tiene su propio almacén: Settings, Privacy and Security, Certificates, Authorities,
Import (ajustes, privacidad y seguridad, certificados, autoridades, importar), y marque "Trust
this CA to identify websites" (confiar en esta CA para identificar sitios web).

En Windows, después de descargar el archivo desde la página Agentes:

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Reinicie el navegador después de la importación.

## Conectar

Cada clic en Conectar crea un PIN nuevo en el equipo. Escriba el PIN mostrado tras el último
clic.

## Resolución de problemas

Abra `https://<computer>.<DNS domain>:1443/` en el navegador que abre la consola, mientras hay
una sesión abierta. El proxy VNC solo escucha en ese momento.

- Una página con `{"message":"Not Found"}` y sin aviso de certificado: el nombre se resuelve y la
  CA es de confianza.
- Un aviso de certificado: la CA no está importada. Acéptelo ahí para esta sesión, o importe la
  CA.
- Un error de nombre o de conexión: el DNS o el cortafuegos.

Si el equipo del administrador usa Windows, compruebe el puerto desde él durante una sesión:

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

Si VNC falla con "Wrong authentication or server could not be reached" (autenticación errónea o
no se ha podido acceder al servidor) incluso con un PIN nuevo, puede que un `tvnserver` de una
sesión anterior siga en ejecución con la contraseña antigua. El agente no siempre lo detiene.
Compruebe la hora de inicio, deténgalo y vuelva a pulsar Conectar:

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

En el nodo NS8, `vnc` y `vnc_proxy_port` de la tabla de agentes muestran lo que ha comunicado
cada agente. Véase la [guía del administrador](admin-guide.md#en-el-nodo-ns8).
