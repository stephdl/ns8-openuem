# Architektur

[English](../architecture.md) · [Français](../fr/architecture.md) · [Español](../es/architecture.md) · [Italiano](../it/architecture.md) · **Deutsch**

Wie ns8-openuem intern funktioniert. Zur täglichen Nutzung des Moduls siehe das
[Administrationshandbuch](admin-guide.md).

## Netzwerk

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

Das Modul fordert von NS8 vier lokale TCP-Ports an, in dieser Reihenfolge: Konsole, OCSP,
Dex, Registrierung. Sie lauschen nur auf 127.0.0.1, und Traefik leitet zu ihnen weiter:

| Route | Ziel | Hinweise |
|---|---|---|
| `https://<host>/` | Konsole | HTTPS mit einem Zertifikat der OpenUEM-CA, Traefik überspringt die Prüfung |
| `https://<host>/dex` | Dex | nur bei aktiviertem Single Sign-on |
| `https://<host>/enroll` | Registrierungsserver | Präfix wird entfernt, liefert nur `ca.cer` |
| `http://<host>/ocsp` | OCSP-Responder | einfaches HTTP, wie jeder OCSP-Responder |

NATS ist der einzige öffentliche Port des Pods, wenn RustDesk ausgeschaltet ist. Er ist eine
Einstellung des Moduls, standardmäßig 4433, und stammt nicht aus der NS8-Portvergabe. Der
NATS-Port einer zweiten Instanz auf dem Knoten beginnt beim nächsten freien Port. Der Port
muss außerhalb des Bereichs der Portvergabe bleiben, 20000 bis 45000.

Der Registrierungsserver außerhalb des Pods hat seinen eigenen öffentlichen TCP-Port,
ENROLL_PORT. Er wird auf dieselbe Weise gewählt, ab 4434, und wird in den Einstellungen nicht
angezeigt. configure-module verschiebt ihn, wenn er von einer anderen OpenUEM-Instanz, vom
NATS-Port oder vom RustDesk-Block belegt ist: Der Administrator erhält dafür nie einen Fehler.
Eine Wiederherstellung kopiert ihn nicht, sodass der Zielknoten ihn neu wählt. Der
Firewall-Dienst der Instanz öffnet den NATS-Port, den Registrierungsport und den
RustDesk-Block.

Ist RustDesk eingeschaltet, veröffentlicht der Pod auch den RustDesk-Block: P-1 bis P+3 in
TCP und P in UDP, standardmäßig 11116. Die NS8-Portvergabe kann ihn nicht liefern: hbbs
benötigt einen UDP-Port mit derselben Nummer wie sein TCP-Hauptport, und die Portvergabe
vergibt TCP- und UDP-Ports getrennt. Der Block bleibt unter 20000. configure-module lehnt
einen Block ab, in dem ein Port von einer anderen OpenUEM-Instanz, vom NATS-Port oder von
einem beliebigen Prozess des Knotens verwendet wird, und schlägt den nächsten freien vor. Die
Ports werden beim Erstellen des Pods veröffentlicht: Das Ein- oder Ausschalten von RustDesk
oder ein neuer Basisport erstellt den Pod neu.

NATS prüft den OCSP-Status jedes Client-Zertifikats unter `http://<host>/ocsp`. Innerhalb des
Pods führt der Hostname zu Dex, daher geht NATS über das Traefik des Knotens als HTTP-Proxy,
erreicht unter `cluster-localnode`. Die Action configure wartet auf die OCSP-Route, bevor sie
die Dienste startet: Solange sie nicht existiert, lehnt NATS jeden Client ab.

Der Pod verwendet das Standardnetzwerk pasta, daher protokolliert NATS die echte Adresse der
Agenten. Die Dienste des Knotens, ldapproxy, der Smarthost und Traefik, werden unter
`cluster-localnode` erreicht.

## Container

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

Jede Unit ist an `openuem.service` gebunden. Jede Unit wartet auf die, die sie benötigt:
PostgreSQL muss Verbindungen annehmen, und der OCSP-Responder muss seinen Health-Check
beantworten, bevor NATS startet.

`openuem-certs` führt das Skript `create-certs.sh` des cert-manager-Images aus. Es erzeugt nur
die fehlenden Zertifikate und schreibt dann die NATS-Konfiguration. Die Anmeldung per
Zertifikat ist ausgeschaltet, daher erzeugt es nie das Administratorzertifikat. Es fügt der
NATS-Konfiguration `ocsp_cache: { type: none }` hinzu: Standardmäßig behält NATS jede
OCSP-Antwort einen Tag lang, sodass sich ein widerrufenes Zertifikat noch verbinden könnte.

Der cert-manager-Worker verwendet den CA-Schlüssel, um das VNC-Zertifikat jedes zugelassenen
Agenten zu signieren. Der Registrierungsserver verwendet ihn über einen kurzlebigen
cert-manager-Container, um die Agentenzertifikate zu signieren.

`openuem-restart` startet den Pod oder startet jede Unit neu, wenn sich ein von den Units
gelesener Wert geändert hat. systemd startet die Kinder des Pods nicht von selbst neu, daher
listet das Skript sie alle auf.

## Zustand des Moduls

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

Die nicht geheimen Einstellungen liegen in `state/environment`, gelesen von den
systemd-Units. Die Datenbank, NATS JetStream und Dex behalten ihre Daten in Podman-Volumes:
`pgdata`, `jetstream` und `dex-data`. Nur die Datenbank geht ins Backup, als Dump.

`openuem-apply-config` schreibt die NS8-Einstellungen in die OpenUEM-Datenbank. Es wartet auf
die Konsole, die beim ersten Start ihre Tabellen und das Konto `openuem` anlegt. Dann schaltet
es die Anmeldung per Zertifikat und die Selbstregistrierung aus, setzt das
Administratorpasswort als argon2id-Hash, kopiert den Smarthost, schreibt den RustDesk-Server
in die globale Zeile von `rustdesks` und konfiguriert Single Sign-on. Es läuft unter einer
Sperre: configure-module, das Update und die beiden Events können es gleichzeitig aufrufen.

## Zertifikate

`certs-signature.json` speichert den Host und die in die Zertifikate geschriebenen
Organisationsfelder. Bei jedem configure entfernt eine Änderung dieser Felder ohne Agenten
alle Zertifikate: `openuem-certs` erzeugt sie beim nächsten Start neu. Mit Agenten verweigert
die Validierung die Änderung. Der NATS-Port und die DNS-Domäne der Computer sind auf dieselbe
Weise gesperrt.

Das Modul zählt die Agenten in der Datenbank. Antwortet die Datenbank nicht, ist die Anzahl
unbekannt, und die Änderung wird ebenfalls abgelehnt: Eine falsche Anzahl würde die CA
registrierter Agenten entfernen.

Dex erhält ein eigenes selbstsigniertes Zertifikat für den Host. Innerhalb des Pods führt der
Hostname zu 127.0.0.2, wo Dex auf 443 antwortet. Die Konsole vertraut diesem Zertifikat und
erreicht den Issuer ohne Let's Encrypt.

## Registrierung

Jeder Computer erhält sein eigenes Agentenzertifikat, signiert bei der Registrierung. Der
Administrator deklariert zuerst den Computer. Seine Installationsbefehle enthalten ein
Einmal-Token, kein Zertifikat.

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

NATS ordnet einen Client seinen Berechtigungen über den Zertifikatsinhaber zu. Jedes
Agentenzertifikat hat den Inhaber `CN=OpenUEM Agent,OU=agent,...` und erhält daher die
Agentenberechtigungen. Der Agent selbst liest sein Zertifikat nicht: Er lädt nur `agent.cer`
und `agent.key`.

Das Token wird vor der Signatur verbraucht, sodass zwei Anfragen mit demselben Token nicht
beide ein Zertifikat erhalten können. Schlägt die Signatur fehl, zum Beispiel bei gestopptem
Pod, antwortet der Server mit 503 und gibt das Token zurück. Die Signatur dauert etwa zwei
Sekunden.

`computers.json` enthält die Computer und die Seriennummer ihres aktuellen Zertifikats. Die
Datei wird gesichert, da die Seriennummern zur Tabelle `certificates` der Datenbank passen.
Die Token-Tabelle, `secrets/enroll-tokens.json`, enthält nur SHA-256-Digests der Tokens und
den Computer, zu dem jedes gehört. Sie ist vom Backup und vom Klon ausgenommen. Eine einzige
Antwort, 404, deckt jedes abgelehnte Token ab. Der Server protokolliert die Client-Adresse und
den Status, nie den Pfad, da er das Token enthält.

Der Core behält die Task-Ausgabe stundenlang in Redis. Die Oberfläche sendet mit
`add-computer` und `reissue-computer` einen öffentlichen Schlüssel, und die Befehle kommen für
den Browser verschlüsselt zurück, wobei RSA-OAEP einen AES-GCM-Schlüssel verpackt. Ohne
Schlüssel, wie mit `api-cli`, ist die Ausgabe im Klartext.

### Widerruf

`revoke-computer` und `remove-computer` fügen die Seriennummer der Tabelle `revocations`
hinzu. Der OCSP-Responder liest diese Tabelle, und NATS fragt ihn bei jeder Verbindung. NATS
prüft ein Zertifikat nur, wenn sich der Client verbindet, daher startet die Action
anschließend allein `nats-app` neu, mit `--job-mode=ignore-dependencies`: Ein einfacher
Neustart geht das `Requires=` von `openuem.service` hinauf und startet den ganzen Pod neu. Die
anderen Agenten verbinden sich sofort wieder.

`reissue-computer` erzeugt ein neues Token und behält das aktuelle Zertifikat. Registriert
sich der Computer erneut, wird seine alte Seriennummer als ersetzt widerrufen, ohne
NATS-Neustart: Der Agent startet ohnehin mit seinem neuen Zertifikat neu. Widerrufen Sie
zuerst, um einen Computer abzuschneiden, dessen Schlüssel gestohlen sein könnte.

Die Verknüpfung zwischen einem Computer und seinem Agenten ist der Hostname, nur das erste
Label, verglichen ohne Beachtung der Groß- und Kleinschreibung. Der Agent erzeugt seine UUID
nach der Registrierung, und das Zertifikat enthält sie nicht.

Ändern sich die Zertifikatsfelder ohne Agenten, wird die CA neu erstellt. Die Seriennummern
der Computer sind dann ungültig: Das Modul löscht sie und verwirft die ausstehenden Tokens.

`GET /enroll/ca.cer` ist öffentlich: Der Browser des Administrators benötigt die CA für die
Fernunterstützung. Die Traefik-Route liefert sonst nichts aus. Ein dorthin gesendetes Token,
aus einem Befehl, der vor dem Registrierungsport erzeugt wurde, erhält 404.

Der Registrierungsport hat ein von der OpenUEM-CA für den Host signiertes Zertifikat, in
`state/enroll`. `openuem-enroll.service` prüft es vor jedem Start und stellt ein neues aus,
wenn sich der Host geändert hat, die CA neu erstellt wurde oder weniger als 60 Tage übrig
sind. `openuem-enroll-renew.timer` führt dieselbe Prüfung jeden Tag aus und startet
`openuem-enroll.service` nur neu, wenn er ein neues Zertifikat geschrieben hat.
`state/enroll` ist nicht im Backup: Eine Wiederherstellung oder ein Klon stellt es neu aus.
Die Befehle enthalten den SHA-256 der CA und hängen daher weder von Traefik noch von dessen
Zertifikat oder von Let's Encrypt ab.

Die Befehle laden `enroll.sh` und `enroll.ps1` aus diesem Repository herunter, beim Tag des
Releases oder beim Commit des Builds. Ein Branch bewegt sich und wird nach dem Merge gelöscht.

## Backup und Wiederherstellung

`module-dump-state` erstellt vor jedem Restic-Backup einen Dump der Datenbank, und
`module-cleanup-state` entfernt den Dump danach. Eine gestoppte Datenbank lässt das Backup
fehlschlagen, anstatt eines ohne Daten zu speichern. Ein nie konfiguriertes Modul hat keine
Datenbank und wird ohne Dump gesichert.

Die Wiederherstellung lädt den Dump mit einem temporären PostgreSQL-Container in ein neues
Volume `pgdata` und führt dann configure-module mit den wiederhergestellten Einstellungen aus.
Ein Backup mit Zertifikaten und ohne Dump wird abgelehnt: Diese Agenten wären verloren.

Wiederherstellung und Klon behalten den NATS-Port. Belegt ihn eine andere Instanz des
Knotens, startet das Modul nicht und protokolliert eine Warnung. Ein Klon auf demselben Knoten
wird außerdem aus der Liste der Units und Timer entfernt, die der Core aktiviert, sodass er
nie mit der Quelle um den Port streitet.

Das RustDesk-Schlüsselpaar ist im Backup. Eine Wiederherstellung oder ein Klon behält seinen
RustDesk-Block, wenn er frei ist, sonst wechselt er zum nächsten freien Block.

Ein Klon ohne Route, weil die Quelle den Host besitzt, wird nicht durch seine Agenten
gesperrt: Diese Agenten sprechen mit der Quelle.

## Actions

| Action | Zweck |
|---|---|
| `create-module` | das Datenbankpasswort und den JWT-Schlüssel der Konsole erzeugen |
| `configure-module` | validieren, speichern, die Firewall öffnen, Zertifikate, Routen, starten, anwenden |
| `get-configuration` | Einstellungen, Anzahl der Agenten, Sperr- und Routenzustand für die Oberfläche |
| `add-computer` | einen Computer deklarieren, seine Installationsbefehle zurückgeben |
| `list-computers` | Computer mit ihrem Zustand und dem Agenten mit demselben Hostnamen |
| `reissue-computer` | neues Token und neue Installationsbefehle für einen Computer |
| `revoke-computer` | das Zertifikat eines Computers widerrufen, NATS neu starten |
| `remove-computer` | einen Computer widerrufen und vergessen |
| `restore-module` | die Einstellungen kopieren, den Dump laden, konfigurieren |
| `clone-module` | konfigurieren, oder gestoppt bleiben, wenn der NATS-Port belegt ist |
| `destroy-module` | die Ports von NATS, Registrierung und RustDesk schließen, die Benutzerdomäne freigeben |

Die Schritte von `configure-module`:

```mermaid
flowchart LR
    V["01-05<br/>validate host, port,<br/>settings, domain, lock"] --> S["10save"] --> F["20firewall"] --> C["30certificates"] --> O["70ocsp_route"] --> ST["80start_services"] --> AP["90apply"] --> R["95route"]
```

Die Konsolenroute kommt zuletzt: Ein abgelehntes Let's-Encrypt-Zertifikat lässt die Action erst
fehlschlagen, nachdem die Dienste laufen.
