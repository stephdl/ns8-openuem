# Administrationshandbuch

[English](../admin-guide.md) · [Français](../fr/admin-guide.md) · [Español](../es/admin-guide.md) · [Italiano](../it/admin-guide.md) · **Deutsch**

Dieses Handbuch richtet sich an den NS8-Administrator, der das Modul betreibt und die Computer
registriert. Die Fernunterstützung hat ein eigenes [Handbuch](remote-assistance.md). Wie das
Modul intern funktioniert, steht in [Architektur](architecture.md).

Die Beispiele verwenden die Instanz `openuem1`.

## Installation

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

Die Ausgabe des Befehls liefert den Namen der Instanz, zum Beispiel `openuem1`.

## Seiten des Moduls

**Status** zeigt die Dienste, die Anzahl der registrierten Agenten, einen Link zur Konsole,
die Images und die Volumes.

**Agenten** zeigt die NATS-Adresse der Agenten, die Liste der Computer mit ihren
Installationsbefehlen für Linux und Windows sowie den ID-Server, den Relay-Server und den
Schlüssel von RustDesk, die im RustDesk-Client des Administratorcomputers einzutragen sind.
Die Seite verlinkt auch das CA-Zertifikat von OpenUEM, für die Fernunterstützung im Browser.

**Einstellungen** ist in Bereiche unterteilt, von denen jeder eine eigene Schaltfläche
Speichern hat: Konsole (Host und Let's Encrypt), Administrator (Passwort), Single Sign-on,
Fernwartung mit RustDesk (siehe [Fernunterstützung](remote-assistance.md#rustdesk)), Benachrichtigungen
(Absenderadresse) und Zertifikatswerte (NATS-Port, Organisation, Land und DNS-Domäne der
Computer). Das Speichern ändert nur die Werte des jeweiligen Bereichs. Die anderen Bereiche
behalten, was Sie eingegeben haben.

Die tägliche Arbeit an den Computern findet in der OpenUEM-Konsole statt, unter
`https://<host>/`.

## Erste Konfiguration

Bei einer neuen Instanz zeigt **Einstellungen** nur Konsole, Zertifikatswerte und
Administrator, mit nur einer Schaltfläche Speichern. Single Sign-on, RustDesk und Benachrichtigungen
erscheinen nach dem ersten Speichern. Eine Warnung weist darauf hin, dass sich Host,
NATS-Port, Organisation, Land und DNS-Domäne der Computer nicht mehr ändern können, sobald ein
Computer registriert ist. Wählen Sie diese Werte also mit Sorgfalt.

Senden Sie über die Befehlszeile mindestens `host`, `admin_password`, `org_name` und
`org_country`:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Spätere Aufrufe senden nur die zu ändernden Felder. Eine Anfrage ohne `host` behält den
gespeicherten.

Let's Encrypt benötigt für `host` einen gültigen öffentlichen Domainnamen, der auf den Knoten
zeigt. Setzen Sie `lets_encrypt` nur dann auf `true`, sonst schlägt die Zertifikatsanforderung
fehl. Ohne Let's Encrypt liefert Traefik ein selbstsigniertes Zertifikat aus. Die
Registrierung hängt nicht davon ab: Sie hat ihren eigenen Port und ihr eigenes Zertifikat,
siehe [Agenten registrieren](#agenten-registrieren).

Das Administratorpasswort ist das Passwort des lokalen Kontos `openuem` der Konsole. Es
braucht 12 bis 64 Zeichen, mit einem Großbuchstaben, einem Kleinbuchstaben, einer Ziffer und
einem der Zeichen `. , _ + : @ % ^ = ~ -`. Kein anderes Sonderzeichen ist erlaubt. Leer
behält das aktuelle.

### In die Zertifikate geschriebene Felder

Das erste Speichern erstellt die OpenUEM-CA und die Zertifikate aller Dienste und der
Agenten. Diese Felder werden in sie geschrieben:

| Feld | Standard | Verwendung |
|---|---|---|
| `host` | keiner | Konsole, NATS-Servername, OCSP-URL `http://<host>/ocsp` |
| `nats_port` | 4433 oder der nächste freie Port | öffentlicher Port, über den sich die Agenten verbinden |
| `org_name` | `OpenUEM` | Organisation der Zertifikate |
| `org_country` | keiner | zwei Großbuchstaben, zum Beispiel `FR` |
| `org_province`, `org_locality`, `org_address` | leer | Rest des Zertifikatsinhabers |
| `agents_domain` | der Host ohne sein erstes Label | Name jedes Computers für die Fernunterstützung |

Die Organisationsfelder lehnen `, " ' \ = + < > ; #` ab: Sie gehen in die
NATS-Autorisierungsliste ein.

Wählen Sie sie vor dem ersten Agenten. Solange Agenten registriert sind, verweigert das Modul
ihre Änderung, da jeder Agent die Verbindung verlieren würde. Die Einstellungen zeigen sie
dann gesperrt an. Vor dem ersten Agenten erstellt eine Änderung alle Zertifikate neu.

Der NATS-Port muss außerhalb des Bereichs der NS8-Portvergabe liegen, 20000 bis 45000, und
darf von keinem anderen Modul oder Prozess auf dem Knoten verwendet werden. Das Modul öffnet
ihn in der Firewall.

### Firewall

Die Computer erreichen zwei TCP-Ports des Knotens: den NATS-Port und den Registrierungsport.
Das Modul öffnet beide in der Firewall. Der Registrierungsport wird vom Modul gewählt, ab
4434, und wird in den Einstellungen nicht angezeigt. Lesen Sie ihn in der Umgebung der Instanz
ab, oder in der Option `--port` eines Installationsbefehls:

```sh
runagent -m openuem1 env | grep ENROLL_PORT
```

Ein Netzwerk, das nur Port 443 nach außen lässt, blockiert die Registrierung. Öffnen Sie den
Registrierungsport in Richtung des Knotens.

### Single Sign-on

Wählen Sie in den Einstellungen eine NS8-Benutzerdomäne und eine Zugriffsgruppe. Nur
Mitglieder dieser Gruppe können sich anmelden, und jedes von ihnen erhält volle Kontrolle über
alle Computer. Die Gruppe ist Pflicht: Ohne sie erhielte jeder Benutzer der Domäne diese
Kontrolle.

```sh
api-cli run module/openuem1/configure-module --data '{"user_domain": "example.org", "access_group": "uem-admins"}'
```

Die Konsole zeigt dann neben der lokalen Anmeldung eine Schaltfläche für Single Sign-on. Sie
läuft über Dex unter `https://<host>/dex`, das den Benutzer und die Gruppe in der
Benutzerdomäne prüft. Bei der ersten Anmeldung wird in OpenUEM ein Konto angelegt.

Das lokale Konto `openuem` funktioniert weiterhin. Wird die Benutzerdomäne entfernt, schaltet
sich Single Sign-on ab und nur das lokale Konto bleibt. Senden Sie ein leeres `user_domain`,
um es abzuschalten.

### E-Mail

OpenUEM versendet seine Benachrichtigungen über den Smarthost des Clusters. Das Modul kopiert
die Smarthost-Einstellungen bei jedem Speichern und bei jeder Änderung des Smarthosts nach
OpenUEM. Ohne Smarthost geht keine E-Mail raus, und die Einstellungen zeigen eine Warnung.

Der Absender ist `noreply@<host>`, sofern `mail_from` nicht gesetzt ist.

## Agenten registrieren

Öffnen Sie die Seite **Agenten** und klicken Sie auf **Computer hinzufügen**. Geben Sie den
Hostnamen des Computers und optional eine Beschreibung an. Das Modul zeigt die
Installationsbefehle einmal an. Sie enthalten ein Token, das einmal funktioniert und nach 24
Stunden abläuft.

Bei der Registrierung signiert das Modul ein neues Zertifikat nur für diesen Computer. Das
Token ist dann verbraucht. Speichern Sie die Befehle nicht in einem Skript, einem Ticket oder
einem Chat: Wer sie zuerst ausführt, erhält das Zertifikat.

Die Seite verknüpft einen Computer über den Hostnamen mit seinem Agenten. Verwenden Sie den
Namen, den der Computer meldet, kurz oder vollständig: Nur das erste Label wird verglichen.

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

Führen Sie den Befehl in einer Shell als root aus. Das Skript installiert das deb- oder
rpm-Paket `openuem-agent`, unter Enterprise Linux mit EPEL. Es schreibt die Zertifikate nach
`/etc/openuem-agent/certificates`, setzt den NATS-Server, den VNC-Proxy-Port 1443 und den
SFTP-Port 2022 und öffnet beide Ports in firewalld oder ufw.

### Windows

Führen Sie den Befehl in PowerShell als Administrator aus. Das Skript lädt das
Installationsprogramm des Agenten herunter und führt es mit den Zertifikaten und denselben
Ports aus.

### Registrierungsport und Zertifikat

Die Registrierung läuft nicht über Traefik. Die Computer erreichen sie mit TLS auf dem
Registrierungsport, siehe [Firewall](#firewall). Sein Zertifikat ist von der OpenUEM-CA für
den Host signiert. Das Modul stellt es neu aus, wenn sich der Host ändert sowie nach einer
Wiederherstellung oder einem Klon. Das Zertifikat gilt 825 Tage. Eine tägliche Prüfung
erneuert es, wenn weniger als 60 Tage übrig sind, und startet dann den Registrierungsdienst
neu. Jeder Start des Dienstes führt dieselbe Prüfung aus. Um es sofort zu erneuern, führen Sie
aus:

```sh
runagent -m openuem1 systemctl --user restart openuem-enroll
```

Der Befehl enthält den SHA-256-Fingerabdruck der OpenUEM-CA. Das Skript lädt die CA vom
Registrierungsport herunter, prüft den Fingerabdruck und vertraut dann nur dieser CA. Let's
Encrypt, ein Neustart oder eine Neuinstallation von Traefik ändern nichts: Die Befehle
funktionieren weiter, bis das Token abläuft.

Das Skript bricht ab, bevor es etwas installiert, wenn:

- die CA nicht zum Befehl passt: "the CA of host:port does not match the install command".
  Der Befehl wurde von einer anderen Instanz erzeugt, oder die Zertifikate wurden neu
  erstellt;
- das Serverzertifikat für den Host nicht gültig oder nicht von der CA signiert ist: "the
  certificate of host:port is not valid for host or not signed by the OpenUEM CA". Der
  Hostname des Befehls führt zu einem anderen Server;
- der Port nicht antwortet: "port N of host is not reachable, check the firewall".

Befehle, die vor dem Update angezeigt wurden, das die Registrierung auf einen eigenen Port
verlegt hat, funktionieren nicht mehr: Sie erhalten "the token was refused". Erstellen Sie
neue Befehle mit **Neue Installationsbefehle** im Menü des Computers.

### Die Computer verwalten

Jeder Computer hat einen Zustand. **Wartet auf Installation** bedeutet, dass das Token noch
nicht verwendet wurde. **Registriert** bedeutet, dass der Computer sein Zertifikat hat.
**Token abgelaufen** bedeutet, dass das Token nicht rechtzeitig verwendet wurde.
**Widerrufen** bedeutet, dass das Zertifikat nicht mehr funktioniert.

Das Menü eines Computers bietet drei Aktionen:

- **Neue Installationsbefehle** erzeugt ein neues Token. Verwenden Sie es, wenn das Token
  abgelaufen ist, die Befehle verloren gingen oder der Computer neu installiert wurde. Das
  aktuelle Zertifikat bleibt gültig, bis sich der Computer mit dem neuen Token registriert,
  dann wird es widerrufen.
- **Widerrufen** widerruft das Zertifikat sofort. Das Modul startet NATS neu, sodass der
  Agent dieses Computers abgeschnitten wird und sich jeder andere Agent innerhalb weniger
  Sekunden wieder verbindet.
- **Entfernen** widerruft das Zertifikat und entfernt den Computer aus der Liste. Der Agent
  bleibt in der OpenUEM-Konsole: Löschen Sie ihn auch dort.

### Mit dem gemeinsamen Zertifikat registrierte Agenten

Ältere Versionen des Moduls gaben jedem Agenten dasselbe Zertifikat. Diese Agenten
funktionieren weiter. Die Seite Agenten listet sie als Agenten ohne Computer auf. Um einem
davon ein eigenes Zertifikat zu geben, fügen Sie einen Computer mit demselben Hostnamen hinzu
und führen Sie seine Befehle darauf aus. Das Skript ersetzt das Zertifikat und startet den
Agenten neu.

### Den Agenten zulassen

Jeder neue Agent erscheint in der Konsole, Seite Agenten. Öffnen Sie sein Menü `...` und
klicken Sie auf Zulassen. Die Zulassung sendet dem Agenten das Zertifikat, das VNC
verschlüsselt. Ohne sie bleibt die Fernunterstützung aus. Der Agent meldet sich alle 60
Minuten: Starten Sie ihn neu, um die Änderung sofort zu sehen.

## Backup, Wiederherstellung und Klonen

Das Backup des Moduls enthält die Secrets, die Zertifikate, den RustDesk-Schlüssel und einen
Dump der OpenUEM-Datenbank. Der Dump wird bei jedem Backup erstellt und danach entfernt. Das
Modul muss während des Backups laufen, sonst schlägt das Backup fehl.

Die Liste der Computer ist im Backup, mit der Seriennummer jedes Zertifikats. Die
Registrierungstokens sind nicht im Backup und werden nicht geklont. Eine wiederhergestellte
oder geklonte Instanz akzeptiert nie ein Token der Quelle: Erstellen Sie neue Befehle für die
Computer, die noch auf die Installation warten. Der Registrierungsport wird auf dem Zielknoten
neu gewählt und kann sich ändern, was nichts beeinträchtigt, da die alten Befehle ohnehin
ungültig sind.

Eine Wiederherstellung oder ein Klon ist eine vollständige Kopie: gleicher Host, gleiche
Zertifikate, gleiche Datenbank. Die Kopie listet die Computer der Quelle auf, und ihre
Datenbank enthält dieselben Agenten.

### Wiederherstellen

Verwenden Sie nach einem Ausfall eine Wiederherstellung, mit demselben Host. Eine
Wiederherstellung bringt die Zertifikate und die Datenbank zurück. Die Agenten verbinden sich
wieder, sobald der Hostname zum neuen Knoten führt und der NATS-Port dort offen ist. Der
NATS-Port bleibt derselbe.

Belegt eine andere Instanz desselben Knotens diesen NATS-Port, startet die wiederhergestellte
Instanz nicht. Entfernen Sie die andere Instanz und speichern Sie dann die Einstellungen der
wiederhergestellten.

### Klonen

Verwenden Sie einen Klon, um die Instanz mit demselben Host auf einen anderen Knoten zu
verschieben. Der Klon startet sofort auf dem Zielknoten. Entfernen Sie die Quelle und führen
Sie den Hostnamen zum Zielknoten: Die Agenten folgen, da die Zertifikate und der NATS-Port
dieselben sind. Erstellen Sie auf dem Klon die Installationsbefehle neu, für die Computer, die
noch auf die Installation warten.

Auf demselben Knoten belegt die Quelle den NATS-Port, und der Klon bleibt gestoppt. Entfernen
Sie die Quelle und speichern Sie dann die Einstellungen des Klons, um ihn zu starten.

### Eine Kopie mit einem anderen Host

Der Host, die Organisation, der NATS-Port und die Domäne der Computer sind gesperrt, solange
die Datenbank der Kopie registrierte Agenten enthält. Die Agenten der Quelle zählen mit, daher
lehnt eine wiederhergestellte oder geklonte Instanz einen neuen Host mit demselben Fehler ab
wie die Quelle.

Die Sperre gilt nicht für einen Klon auf demselben Knoten, solange die Quelle noch läuft: Der
Klon hat keine Route, und der Host führt zur Quelle. Speichern Sie die Einstellungen dieses
Klons mit einem neuen Host und einem freien NATS-Port. Auf einem anderen Knoten und nach einer
Wiederherstellung gilt die Sperre. Das Entfernen oder Widerrufen eines Computers hebt die Sperre
nicht auf: Diese Aktionen ändern die Computerliste von NS8 und die Sperrliste, nicht die Agenten
in der Datenbank. Keine Action des Moduls leert diese Tabelle. Um eine getrennte Instanz mit
einem anderen Host zu betreiben, installieren Sie stattdessen eine neue Instanz.

Ein neuer Host oder ein anderes gesperrtes Feld erzeugt auf der Kopie eine neue CA und neue
Zertifikate. Die Agenten der Quelle vertrauen dieser CA nicht und bleiben bei der Quelle. Ein
vor der Änderung auf der Kopie registrierter Computer muss mit neuen Installationsbefehlen
erneut registriert werden.

Eine Wiederherstellung, ein Klon und eine Verschiebung deaktivieren Let's Encrypt, weil das DNS
möglicherweise noch auf den alten Knoten zeigt. Aktivieren Sie es in den Einstellungen wieder,
wenn der Hostname auf den neuen Knoten zeigt.

## Update

Ein Update startet jeden Container neu und wendet die Einstellungen erneut an, für den Fall,
dass die Konsole ihr Datenbankschema geändert hat.

Das erste Update mit dem Registrierungsport wählt ihn, öffnet ihn in der Firewall und startet
darauf den Registrierungsserver, ohne erneutes Speichern der Einstellungen. Registrierte
Agenten funktionieren weiter.

## Deinstallation

```sh
remove-module --no-preserve openuem1
```

Das Modul schließt die Ports von NATS, Registrierung und RustDesk und gibt die Benutzerdomäne
frei. Die Agenten bleiben auf den Computern installiert und versuchen, sich wieder zu
verbinden. Entfernen Sie sie von Hand von den Computern.

## Fehlerbehebung

Der Agent meldet sich alle 60 Minuten. Starten Sie ihn neu, um nach einer Änderung eine
Meldung zu erzwingen.

### Auf dem NS8-Knoten

Listen Sie die Agenten und ihre Meldungen auf:

```sh
runagent -m openuem1 podman exec postgres-app psql -U openuem -d openuem -Atc \
    "select hostname, agent_status, certificate_ready, vnc, vnc_proxy_port, sftp_port, ip from agents"
```

`certificate_ready` bleibt `f`, bis der Agent zugelassen ist und eine neue Meldung gesendet
hat.

Prüfen Sie die Dienste und die Konfiguration:

```sh
runagent -m openuem1 systemctl --user list-units --all "*.service"
api-cli run module/openuem1/get-configuration
```

Lesen Sie die Protokolle der Instanz:

```sh
journalctl _UID=$(id -u openuem1) --since -1h | grep -iE "error|cert"
```

Prüfen Sie den Registrierungsport von einem Computer aus. Laden Sie die CA herunter und senden
Sie dann ein falsches Token mit dieser CA als einzigem Vertrauensanker. Es muss 404 erhalten:

```sh
curl -sk -o ca.cer https://<host>:<port>/ca.cer
curl -s --cacert ca.cer -o /dev/null -w "%{http_code}\n" https://<host>:<port>/AAAAAAAAAAAAAAAAAAAAAAAA
```

`000` mit einem Zertifikatsfehler bedeutet, dass der Hostname nicht zum Zertifikat passt. Eine
Zeitüberschreitung bedeutet, dass der Port zwischen dem Computer und dem Knoten geschlossen
ist.

Prüfen Sie, dass die Konsole den SFTP-Port eines Agenten erreicht:

```sh
runagent -m openuem1 podman exec postgres-app bash -c "timeout 5 bash -c '</dev/tcp/<agent ip>/2022' && echo ok"
```

### Auf einem Linux-Computer

```sh
systemctl status openuem-agent openuem-agent-updater
journalctl -u openuem-agent --since -1h
ls /etc/openuem-agent/certificates
grep -E "NATSServers|VNCProxyPort|SFTPPort" /etc/openuem-agent/openuem.ini
ss -ltnp | grep openuem-agent
firewall-cmd --list-ports
systemctl restart openuem-agent
```

`server.cer` und `server.key` erscheinen nach der Zulassung in `certificates/`.
Der VNC-Proxy lauscht auf 1443 nur, während eine Sitzung offen ist. SFTP lauscht ständig auf
2022.

Schlägt der Agent mit `status=216/GROUP` fehl, fehlt die Gruppe. Das RPM legt sie nicht an:

```sh
groupadd -r openuem-agent
chgrp -R openuem-agent /etc/openuem-agent
systemctl restart openuem-agent openuem-agent-updater
```

### Auf einem Windows-Computer

Führen Sie PowerShell als Administrator aus. Ohne das liefern der Zertifikatsordner und der
Dienst einen Zugriffsfehler.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

Schlägt die Registrierung mit "the underlying connection was closed" fehl, lädt der Befehl ein
altes `enroll.ps1` herunter. Aktualisieren Sie die Instanz und lassen Sie die Befehle erneut
anzeigen.

Probleme der Fernunterstützung werden in ihrem
[Handbuch](remote-assistance.md#fehlerbehebung) behandelt.
