# ns8-openuem

[English](README.md) · [Français](README.fr.md) · [Español](README.es.md) · [Italiano](README.it.md) · **Deutsch**

[OpenUEM](https://openuem.eu) Endpoint-Management für [NethServer 8](https://github.com/NethServer/ns8-core).
Inventarisierung, Softwareverteilung, Updates und Fernunterstützung für Windows- und
Linux-Computer. Das Modul ergänzt, was einer reinen OpenUEM-Installation auf NS8 fehlt: die
Registrierung der Agenten mit einem einzeiligen Befehl, mit einem Einmal-Token und einem Zertifikat
pro Computer, Single Sign-on mit einer NS8-Benutzerdomäne, E-Mail über den Smarthost des
Clusters sowie Backup, Wiederherstellung und Klonen mit den NS8-Werkzeugen.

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

Die Administrationskonsole läuft über Traefik. Die Agenten verbinden sich direkt mit NATS auf
einem öffentlichen TCP-Port, standardmäßig 4433, mit einem Client-Zertifikat. Die
Installationsbefehle registrieren einen Computer auf einem zweiten öffentlichen TCP-Port,
standardmäßig 4434, mit von der OpenUEM-CA signiertem TLS: Sie hängen weder von Traefik noch
von Let's Encrypt ab. Die Fernunterstützung mit VNC geht vom Browser des Administrators direkt
zum Computer, nie über NS8. Die Fernunterstützung mit RustDesk läuft über den RustDesk-Server,
den das Modul betreiben kann, auf festen Ports unter 20000.

## Dokumentation

- [Administrationshandbuch](docs/de/admin-guide.md): Installation, Einstellungen, Single Sign-on,
  Registrierung der Agenten, Backup und Wiederherstellung, Fehlerbehebung.
- [Fernunterstützung](docs/de/remote-assistance.md): der RustDesk-Server des Moduls, oder VNC auf
  den Computern mit DNS und der CA, der der Browser des Administrators vertrauen muss.
- [Architektur](docs/de/architecture.md): Netzwerk, Container, Zertifikate, Registrierung,
  Actions.

## Schnellstart

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

Die Ausgabe des Befehls liefert den Namen der Instanz, zum Beispiel `openuem1`. Füllen Sie
dann die Seite Einstellungen aus, oder:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Let's Encrypt benötigt für `host` einen gültigen öffentlichen Domainnamen, der auf den Knoten
zeigt. Setzen Sie `lets_encrypt` nur dann auf `true`, sonst schlägt die Zertifikatsanforderung
fehl.

Öffnen Sie die Konsole unter `https://<host>/` und melden Sie sich als `openuem` mit dem
Administratorpasswort an.

Wählen Sie vor dem ersten Agenten den Host, den NATS-Port, die Organisation und die
DNS-Domäne der Computer. Sie werden in die Zertifikate der Agenten geschrieben, daher
verweigert das Modul ihre Änderung, solange Agenten existieren. Öffnen Sie dann die Seite
Agenten, fügen Sie jeden Computer hinzu und führen Sie auf ihm seine Installationsbefehle
aus. Siehe [Agenten registrieren](docs/de/admin-guide.md#agenten-registrieren).

## Bekannte Einschränkungen

- NATS gibt jedem Agentenzertifikat dieselben Berechtigungen. Ein gestohlenes Zertifikat kann
  als beliebiger Agent auftreten, bis Sie es widerrufen. Berechtigungen pro Agent erfordern
  eine Änderung in OpenUEM selbst.
- Das Modul verknüpft einen Computer nur über den Hostnamen mit seinem Agenten. Ein Agent, der
  auf einem anderen als dem angegebenen Computer installiert ist, erscheint als Agent ohne
  Computer.
- Agenten, die vor den Zertifikaten pro Computer registriert wurden, behalten das gemeinsame
  Zertifikat. Sie erscheinen als Agenten ohne Computer, bis Sie sie hinzufügen und ihre
  Befehle erneut ausführen.
- Das Widerrufen eines Computers startet NATS neu: Jeder Agent verbindet sich innerhalb
  weniger Sekunden wieder.
- Es gibt noch kein Registrierungsskript für macOS.
- Die Anmeldung an der Konsole per Zertifikat ist ausgeschaltet. Das lokale Konto `openuem`
  und Single Sign-on sind die einzigen Zugänge.
- Jedes Mitglied der Zugriffsgruppe erhält volle Kontrolle über alle Computer.
- Die Fernunterstützung setzt voraus, dass der Browser des Administrators Port 1443 des
  Computers über den Namen erreicht und der OpenUEM-CA vertraut.
- Der Agent meldet sich alle 60 Minuten. Eine Änderung auf einem Computer erscheint bei seiner
  nächsten Meldung.

## Tests

Die Robot-Framework-Tests in [tests/](tests/) laufen in der CI auf einem frischen NS8-Knoten.
Sie installieren das Modul, prüfen, dass eine Konfiguration ohne Host abgelehnt wird,
konfigurieren es, prüfen, dass die Konsole und die Datenbank antworten, registrieren und
widerrufen einen Computer und entfernen dann das Modul.

Die Unit-Tests der Python-Bibliothek liegen in [tests/unit/](tests/unit/). Sie laufen in
Containern und benötigen nur podman: `tests/unit/run.sh` führt sie mit den Python-Versionen
des NS8-Core aus, und die CI führt sie vor dem Bau der Images aus.

## Übersetzungen

Die Oberfläche ist in Englisch, Französisch, Italienisch, Deutsch, Spanisch, Portugiesisch,
brasilianischem Portugiesisch und Baskisch übersetzt, in
`ui/public/i18n/<lang>/translation.json`. Diese README und die Seiten in `docs/` sind in
Französisch, Spanisch, Italienisch und Deutsch übersetzt, in `README.<lang>.md` und
`docs/<lang>/`.
