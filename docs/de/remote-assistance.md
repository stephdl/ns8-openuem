# Fernunterstützung

[English](../remote-assistance.md) · [Français](../fr/remote-assistance.md) · [Español](../es/remote-assistance.md) · [Italiano](../it/remote-assistance.md) · **Deutsch**

OpenUEM bietet zwei Wege, den Bildschirm eines Computers zu öffnen. RustDesk ist mit diesem
Modul der einfachste: kein Zertifikat zu importieren, kein DNS-Name pro Computer und kein
eingehender Port auf den Computern. VNC benötigt alle drei.

## RustDesk

Das Modul kann einen RustDesk-ID-Server und ein Relay betreiben. Schalten Sie in den
Einstellungen den RustDesk-Server ein, in seinem eigenen Bereich, und speichern Sie. Das Modul
schreibt die Adresse des Servers und seinen Schlüssel in die globalen RustDesk-Einstellungen
der Konsole. Der Administrator gibt in der Konsole nichts ein.

```mermaid
flowchart LR
    A["Admin computer<br/>RustDesk client"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    C["Computer<br/>RustDesk client<br/>openuem-agent"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    subgraph NS8
        S["rustdesk-app<br/>hbbs and hbbr"]
    end
```

Der Server verwendet einen Block fester Ports um einen Basisport P, standardmäßig 11116. hbbs
lauscht auf P-1, P und P+2 in TCP und auf P in UDP. hbbr lauscht auf P+1 und P+3. Der Knoten
öffnet sie alle in der Firewall. P+2 und P+3 sind die WebSocket-Ports, derzeit ungenutzt.

Der Block bleibt unter 20000, außerhalb des Bereichs der NS8-Portvergabe. Beim ersten Mal
nimmt das Modul den ersten freien Block ab 11116, in Schritten von 5. Das Speichern wird
abgelehnt, wenn ein Port des Blocks auf dem Knoten belegt ist, zum Beispiel durch eine andere
OpenUEM-Instanz oder durch ns8-rustdesk, und der Fehler schlägt den nächsten freien Block vor.
Der Basisport kann jederzeit geändert werden: Die Konsole sendet die Adresse des Servers bei
jeder Sitzung an den Computer.

Installieren Sie den RustDesk-Client:

- auf jedem Computer. Ist RustDesk eingeschaltet, installieren ihn die
  Registrierungsbefehle der Seite Agenten zusammen mit dem Agenten (`--rustdesk` für Linux,
  `-RustDesk` für Windows). Der Agent konfiguriert RustDesk, installiert es aber nicht.
- einmal auf dem Administratorcomputer, von <https://rustdesk.com/download>. Der Link der
  Konsole übergibt ihm den Server und den Schlüssel. Sie können den ID-Server, den
  Relay-Server und den Schlüssel, die auf der Seite Agenten angezeigt werden, auch eingeben,
  im Client unter Einstellungen, Netzwerk, ID/Relay-Server.

Die Computer und der Administratorcomputer müssen die TCP- und UDP-Ports des Blocks
erreichen. Ein Netzwerk, das nur 80 und 443 nach außen lässt, blockiert RustDesk.

Die Konsole 0.12.0 setzt den Schlüssel unmaskiert in den `rustdesk://`-Link, und der Client
liest ein `+` als Leerzeichen
([open-uem/openuem-console#508](https://github.com/open-uem/openuem-console/issues/508)).
Das Modul erzeugt einen Schlüssel ohne `+`, um das zu vermeiden. Der Schlüssel ist im Backup.

Das Ausschalten von RustDesk stoppt den Server, schließt die Ports und entfernt die globalen
RustDesk-Einstellungen, die das Modul geschrieben hat. Eine in der Konsole für einen Mandanten
gespeicherte RustDesk-Einstellung hat Vorrang vor der globalen.

## VNC

Der Browser des Administrators verbindet sich über VNC direkt mit dem Agenten. NS8 liegt nicht
auf dem Weg.

```mermaid
flowchart LR
    B[Admin browser] -- "https://host/<br/>console" --> NS8["NS8<br/>OpenUEM console"]
    B -- "wss://computer.domain:1443/ws<br/>certificate of the OpenUEM CA" --> P
    NS8 -- "SFTP :2022" --> P
    subgraph PC[Computer]
        P["openuem-agent<br/>VNC proxy"] --> V["VNC server<br/>x11vnc, TightVNC"]
    end
```

Vier Bedingungen müssen erfüllt sein:

1. Der Agent ist in der Konsole zugelassen und hat damit das Zertifikat, das VNC
   verschlüsselt.
2. Auf dem Computer ist ein VNC-Server installiert.
3. `<computer>.<DNS domain>` wird vom Administratorcomputer aufgelöst, und Port 1443 des
   Computers ist offen.
4. Der Browser des Administrators vertraut der OpenUEM-CA.

## DNS-Domäne der Computer

Die Konsole öffnet `<computer>.<DNS domain>`. Die DNS-Domäne ist eine Einstellung des Moduls,
in den Einstellungen, im Bereich Zertifikatswerte. Ist sie leer, gilt der Host der Konsole
ohne sein erstes Label: `uem.example.org` ergibt `example.org`.

Der Name wird bei der Zulassung auch in das Zertifikat des Agenten geschrieben. Erzeugen Sie
nach einer Änderung die Zertifikate der zugelassenen Agenten in der Konsole neu. Das Modul
verweigert die Änderung, solange Agenten registriert sind.

Ein Linux-Computer meldet möglicherweise seinen vollständigen Namen, zum Beispiel
`PC1.EXAMPLE.ORG`. Die Konsole hängt dann die DNS-Domäne erneut an und öffnet
`pc1.example.org.example.org`. Geben Sie dem Computer einen kurzen Hostnamen, oder tragen Sie
diesen Namen ins DNS ein.

Ein Wildcard-DNS-Eintrag wie `*.example.org` antwortet für jeden Computer mit derselben
Adresse. Legen Sie einen Eintrag pro Computer an, oder eine Zeile in `/etc/hosts` auf dem
Administratorcomputer.

## VNC-Server

### Linux

Das Agentenpaket installiert x11vnc. Auf dem Computer muss eine grafische Sitzung offen sein.

### Windows

Der Agent arbeitet mit TightVNC, UltraVNC oder TigerVNC winvnc. OpenUEM empfiehlt TightVNC,
nur den Server, nicht als Dienst:

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` mit `/quiet` gibt nichts aus, auch wenn die Datei fehlt: Prüfen Sie den
Exit-Code, 0 bedeutet installiert. Der Agent meldet den VNC-Server bei seiner nächsten
Meldung, daher der Neustart.

## Der OpenUEM-CA vertrauen

Der Browser öffnet den VNC-Proxy über einen Websocket. Ein Websocket zeigt keine
Zertifikatswarnung: Vertraut der Browser dem Zertifikat des Computers nicht, trennt er die
Verbindung ohne ein Wort.

Der schnelle Weg: Öffnen Sie einmal `https://<computer>.<DNS domain>:1443/` und akzeptieren
Sie das Zertifikat. Der Browser verwendet diese Ausnahme für den Websocket wieder. Sie geht
beim Neustart des Browsers verloren und wird pro Computer benötigt.

Der dauerhafte Weg: Importieren Sie die OpenUEM-CA einmal. Sie steht auf der Seite Agenten und
unter `https://<host>/enroll/ca.cer`.

Unter Linux liest Chrome den CA-Speicher des Benutzers von NSS (`certutil` ist in
`nss-tools` oder `libnss3-tools`):

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox hat einen eigenen Speicher: Einstellungen, Datenschutz & Sicherheit, Zertifikate,
Zertifizierungsstellen, Importieren, und haken Sie "Dieser CA vertrauen, um Websites zu
identifizieren" an.

Unter Windows, nach dem Herunterladen der Datei von der Seite Agenten:

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Starten Sie den Browser nach dem Import neu.

## Verbinden

Jeder Klick auf Verbinden erzeugt eine neue PIN auf dem Computer. Geben Sie die PIN ein, die
nach dem letzten Klick angezeigt wird.

## Fehlerbehebung

Öffnen Sie `https://<computer>.<DNS domain>:1443/` in dem Browser, der die Konsole öffnet,
während eine Sitzung offen ist. Der VNC-Proxy lauscht nur dann.

- Eine Seite mit `{"message":"Not Found"}` und ohne Zertifikatswarnung: Der Name wird
  aufgelöst, und der CA wird vertraut.
- Eine Zertifikatswarnung: Die CA ist nicht importiert. Akzeptieren Sie sie dort für diese
  Sitzung, oder importieren Sie die CA.
- Ein Namens- oder Verbindungsfehler: DNS oder die Firewall.

Prüfen Sie den Port während einer Sitzung von einem Windows-Administratorcomputer aus:

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

Schlägt VNC auch mit einer neuen PIN mit "Wrong authentication or server could not be
reached" fehl, läuft möglicherweise noch ein `tvnserver` aus einer früheren Sitzung mit dem
alten Passwort. Der Agent beendet ihn nicht immer. Prüfen Sie die Startzeit, beenden Sie ihn
und klicken Sie dann erneut auf Verbinden:

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

Auf dem NS8-Knoten zeigen `vnc` und `vnc_proxy_port` der Agententabelle, was jeder Agent
gemeldet hat. Siehe das [Administrationshandbuch](admin-guide.md#auf-dem-ns8-knoten).
