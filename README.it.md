# ns8-openuem

[English](README.md) · [Français](README.fr.md) · [Español](README.es.md) · **Italiano** · [Deutsch](README.de.md)

Gestione degli endpoint con [OpenUEM](https://openuem.eu) per [NethServer 8](https://github.com/NethServer/ns8-core).
Inventario, distribuzione del software, aggiornamenti e assistenza remota per computer Windows
e Linux. Il modulo aggiunge ciò che manca a una semplice installazione di OpenUEM su NS8:
registrazione degli agenti con una sola riga di comando, con un token monouso e un certificato
per ogni computer, single sign-on con un dominio utenti NS8, posta tramite lo smarthost del
cluster e backup, ripristino e clonazione con gli strumenti di NS8.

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

La console di amministrazione passa da Traefik. Gli agenti si collegano direttamente a NATS su
una porta TCP pubblica, la 4433 per impostazione predefinita, con un certificato client. I
comandi di installazione registrano un computer su una seconda porta TCP pubblica, la 4434 per
impostazione predefinita, con TLS firmato dalla CA di OpenUEM: non dipendono né da Traefik né
da Let's Encrypt. L'assistenza remota con VNC va dal browser dell'amministratore direttamente
al computer, mai attraverso NS8. L'assistenza remota con RustDesk passa dal server RustDesk che
il modulo può eseguire, su porte fisse inferiori a 20000.

## Documentazione

- [Guida per l'amministratore](docs/it/admin-guide.md): installazione, impostazioni, single
  sign-on, registrazione degli agenti, backup e ripristino, risoluzione dei problemi.
- [Assistenza remota](docs/it/remote-assistance.md): il server RustDesk del modulo, oppure VNC sui
  computer, con il DNS e la CA di cui il browser dell'amministratore deve fidarsi.
- [Architettura](docs/it/architecture.md): rete, container, certificati, registrazione, azioni.

## Avvio rapido

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

L'output del comando restituisce il nome dell'istanza, per esempio `openuem1`. Compilare poi la
pagina Impostazioni, oppure:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Let's Encrypt richiede per `host` un nome di dominio pubblico valido, che punti al nodo.
Impostare `lets_encrypt` a `true` solo in questo caso, altrimenti la richiesta del certificato
fallisce.

Aprire la console all'indirizzo `https://<host>/` e accedere come `openuem` con la password
dell'amministratore.

Scegliere l'host, la porta NATS, l'organizzazione e il dominio DNS dei computer prima del primo
agente. Sono scritti nei certificati degli agenti, quindi il modulo rifiuta di modificarli
finché esistono agenti. Aprire poi la pagina Agenti, aggiungere ogni computer ed eseguire su di
esso i relativi comandi di installazione. Vedere
[Registrare gli agenti](docs/it/admin-guide.md#registrare-gli-agenti).

## Limiti noti

- NATS concede gli stessi permessi a tutti i certificati degli agenti. Un certificato rubato
  può agire come qualsiasi agente finché non viene revocato. I permessi per singolo agente
  richiedono una modifica in OpenUEM stesso.
- Il modulo collega un computer al suo agente solo tramite il nome host. Un agente installato
  su un computer diverso da quello dichiarato compare come agente senza computer.
- Gli agenti registrati prima dell'introduzione dei certificati per singolo computer mantengono
  il certificato condiviso. Compaiono come agenti senza computer finché non vengono aggiunti i
  computer ed eseguiti di nuovo i relativi comandi.
- La revoca di un computer riavvia NATS: tutti gli agenti si riconnettono entro pochi secondi.
- Non esiste ancora uno script di registrazione per macOS.
- L'accesso alla console con certificato è disattivato. L'account locale `openuem` e il single
  sign-on sono gli unici modi per accedere.
- Ogni membro del gruppo di accesso ottiene il controllo completo di tutti i computer.
- L'assistenza remota richiede che il browser dell'amministratore raggiunga per nome la porta
  1443 del computer e che si fidi della CA di OpenUEM.
- L'agente invia i dati ogni 60 minuti. Una modifica su un computer compare all'invio
  successivo.

## Test

I test Robot Framework in [tests/](tests/) vengono eseguiti in CI su un nodo NS8 nuovo.
Installano il modulo, verificano che una configurazione senza host venga rifiutata, lo
configurano, verificano che la console e il database rispondano, registrano e revocano un
computer, poi rimuovono il modulo.

I test unitari della libreria Python sono in [tests/unit/](tests/unit/). Vengono eseguiti in
container e richiedono solo podman: `tests/unit/run.sh` li esegue con le versioni di Python del
core NS8, e la CI li esegue prima di creare le immagini.

## Traduzioni

L'interfaccia è tradotta in inglese, francese, italiano, tedesco, spagnolo, portoghese,
portoghese brasiliano e basco, in `ui/public/i18n/<lang>/translation.json`. Questo README e le
pagine di `docs/` sono tradotti in francese, spagnolo, italiano e tedesco, in
`README.<lang>.md` e `docs/<lang>/`.
