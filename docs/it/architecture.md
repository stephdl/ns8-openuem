# Architettura

[English](../architecture.md) · [Français](../fr/architecture.md) · [Español](../es/architecture.md) · **Italiano** · [Deutsch](../de/architecture.md)

Il funzionamento interno di ns8-openuem. Per l'uso quotidiano del modulo, consultare la
[guida per l'amministratore](admin-guide.md).

## Rete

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

Il modulo chiede a NS8 quattro porte TCP locali, in quest'ordine: console, OCSP, Dex,
registrazione. Sono in ascolto solo su 127.0.0.1, e Traefik instrada verso di esse:

| Route | Destinazione | Note |
|---|---|---|
| `https://<host>/` | console | HTTPS con un certificato della CA di OpenUEM, Traefik salta la verifica |
| `https://<host>/dex` | Dex | solo quando il single sign-on è attivo |
| `https://<host>/enroll` | server di registrazione | prefisso rimosso, serve solo `ca.cer` |
| `http://<host>/ocsp` | OCSP responder | HTTP semplice, come ogni OCSP responder |

NATS è l'unica porta pubblica del pod quando RustDesk è disattivato. È un'impostazione del
modulo, 4433 per impostazione predefinita, e non è presa dall'allocatore di NS8. La porta NATS
di una seconda istanza sul nodo parte dalla successiva porta libera. La porta deve restare
fuori dall'intervallo dell'allocatore, da 20000 a 45000.

Il server di registrazione, fuori dal pod, ha una propria porta TCP pubblica, ENROLL_PORT.
Viene scelta nello stesso modo, a partire da 4434, e non è mostrata nelle Impostazioni.
configure-module la sposta quando è occupata da un'altra istanza di OpenUEM, dalla porta NATS o
dal blocco RustDesk: l'amministratore non riceve mai un errore per questa porta. Un ripristino
non la copia, quindi il nodo di destinazione la sceglie di nuovo. Il servizio del firewall
dell'istanza apre la porta NATS, la porta di registrazione e il blocco RustDesk.

Quando RustDesk è attivo, il pod pubblica anche il blocco RustDesk: da P-1 a P+3 in TCP e P in
UDP, 11116 per impostazione predefinita. L'allocatore di NS8 non può fornirlo: hbbs richiede
una porta UDP con lo stesso numero della sua porta TCP principale, e l'allocatore assegna le
porte TCP e UDP separatamente. Il blocco resta sotto 20000. configure-module rifiuta un blocco
in cui una porta è usata da un'altra istanza di OpenUEM, dalla porta NATS o da qualsiasi
processo del nodo, e propone il successivo libero. Le porte vengono pubblicate alla creazione
del pod: l'attivazione o la disattivazione di RustDesk, o una nuova porta base, ricrea il pod.

NATS controlla lo stato OCSP di ogni certificato client su `http://<host>/ocsp`. Dentro il pod
il nome host porta a Dex, quindi NATS passa attraverso il Traefik del nodo come proxy HTTP,
raggiunto su `cluster-localnode`. L'azione configure attende la route OCSP prima di avviare i
servizi: finché non esiste, NATS rifiuta ogni client.

Il pod usa la rete pasta predefinita, quindi NATS registra nel log l'indirizzo reale degli
agenti. I servizi del nodo, ldapproxy, lo smarthost e Traefik, sono raggiunti su
`cluster-localnode`.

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

Ogni unità è legata a `openuem.service`. Ogni unità attende quella di cui ha bisogno:
PostgreSQL deve accettare connessioni, l'OCSP responder deve rispondere al suo controllo di
integrità prima che NATS si avvii.

`openuem-certs` esegue lo script `create-certs.sh` dell'immagine cert-manager. Crea solo i
certificati mancanti, poi scrive la configurazione di NATS. L'accesso con certificato è
disattivato, quindi non crea mai il certificato dell'amministratore. Aggiunge
`ocsp_cache: { type: none }` alla configurazione di NATS: per impostazione predefinita NATS
conserva ogni risposta OCSP per un giorno, quindi un certificato revocato potrebbe ancora
connettersi.

Il worker cert-manager usa la chiave della CA per firmare il certificato VNC di ogni agente
ammesso. Il server di registrazione la usa tramite un container cert-manager di breve durata
per firmare i certificati degli agenti.

`openuem-restart` avvia il pod, oppure riavvia tutte le unità quando è cambiato un valore letto
dalle unità. systemd non riavvia da solo le unità figlie del pod, quindi lo script le elenca
tutte.

## Stato del modulo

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

Le impostazioni non segrete si trovano in `state/environment`, letto dalle unità systemd. Il
database, NATS JetStream e Dex conservano i loro dati in volumi podman: `pgdata`, `jetstream` e
`dex-data`. Solo il database entra nel backup, come dump.

`openuem-apply-config` scrive le impostazioni di NS8 nel database di OpenUEM. Attende la
console, che al primo avvio crea le proprie tabelle e l'account `openuem`. Poi disattiva
l'accesso con certificato e l'auto-registrazione, imposta la password dell'amministratore come
hash argon2id, copia lo smarthost, scrive il server RustDesk nella riga globale di `rustdesks`
e configura il single sign-on. Viene eseguito con un lock: configure-module, l'aggiornamento e
i due eventi possono richiamarlo contemporaneamente.

## Certificati

`certs-signature.json` conserva l'host e i campi dell'organizzazione scritti nei certificati. A
ogni configurazione, una modifica di questi campi in assenza di agenti rimuove tutti i
certificati: `openuem-certs` li crea di nuovo all'avvio successivo. In presenza di agenti, la
convalida rifiuta la modifica. La porta NATS e il dominio DNS dei computer sono bloccati nello
stesso modo.

Il modulo conta gli agenti nel database. Quando il database non risponde, il numero è
sconosciuto e anche in questo caso la modifica viene rifiutata: un conteggio errato
rimuoverebbe la CA di agenti registrati.

Dex riceve un proprio certificato autofirmato per l'host. Dentro il pod il nome host porta a
127.0.0.2, dove Dex risponde sulla 443. La console si fida di quel certificato e raggiunge
l'issuer senza Let's Encrypt.

## Registrazione

Ogni computer riceve un proprio certificato di agente, firmato alla registrazione.
L'amministratore dichiara prima il computer. I suoi comandi di installazione contengono un
token monouso, non un certificato.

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

NATS associa un client ai suoi permessi tramite il soggetto del certificato. Ogni certificato
di agente ha il soggetto `CN=OpenUEM Agent,OU=agent,...`, quindi riceve i permessi di agente.
L'agente stesso non legge il proprio certificato: si limita a caricare `agent.cer` e
`agent.key`.

Il token viene consumato prima della firma, quindi due richieste con lo stesso token non
possono ottenere entrambe un certificato. Quando la firma fallisce, per esempio con il pod
fermo, il server risponde 503 e restituisce il token. La firma richiede circa due secondi.

`computers.json` contiene i computer e il numero di serie del loro certificato attuale. È
incluso nel backup, poiché i numeri di serie corrispondono alla tabella `certificates` del
database. La tabella dei token, `secrets/enroll-tokens.json`, contiene solo i digest SHA-256
dei token e il computer a cui appartiene ciascuno. È esclusa dal backup e dal clone. Un'unica
risposta, 404, copre ogni token rifiutato. Il server registra nel log l'indirizzo del client e
lo stato, mai il percorso, poiché contiene il token.

Il core conserva per ore in Redis l'output dei task. L'interfaccia invia una chiave pubblica
con `add-computer` e `reissue-computer`, e i comandi tornano cifrati per il browser, con
RSA-OAEP che racchiude una chiave AES-GCM. Senza una chiave, come con `api-cli`, l'output è in
chiaro.

### Revoca

`revoke-computer` e `remove-computer` aggiungono il numero di serie alla tabella `revocations`.
L'OCSP responder legge quella tabella e NATS lo interroga a ogni connessione. NATS controlla un
certificato solo quando il client si connette, quindi l'azione riavvia poi il solo `nats-app`,
con `--job-mode=ignore-dependencies`: un semplice riavvio risale il `Requires=` di
`openuem.service` e riavvia l'intero pod. Gli altri agenti si riconnettono subito.

`reissue-computer` crea un nuovo token e mantiene il certificato attuale. Quando il computer si
registra di nuovo, il suo vecchio numero di serie viene revocato come sostituito, senza
riavviare NATS: l'agente si riavvia comunque con il nuovo certificato. Revocare prima per
escludere un computer la cui chiave potrebbe essere stata rubata.

Il collegamento tra un computer e il suo agente è il nome host, solo la prima etichetta,
confrontata senza distinguere maiuscole e minuscole. L'agente crea il proprio UUID dopo la
registrazione e il certificato non lo contiene.

Quando i campi dei certificati cambiano in assenza di agenti, la CA viene creata di nuovo. I
numeri di serie dei computer diventano allora nulli: il modulo li cancella ed elimina i token
in sospeso.

`GET /enroll/ca.cer` è pubblico: il browser dell'amministratore ha bisogno della CA per
l'assistenza remota. La route di Traefik non serve nient'altro. Un token inviato lì, da un
comando creato prima dell'esistenza della porta di registrazione, riceve 404.

La porta di registrazione ha un certificato firmato dalla CA di OpenUEM per l'host, in
`state/enroll`. `openuem-enroll.service` lo controlla prima di ogni avvio e ne emette uno nuovo
quando l'host è cambiato, la CA è stata creata di nuovo o mancano meno di 60 giorni.
`openuem-enroll-renew.timer` esegue ogni giorno lo stesso controllo e riavvia
`openuem-enroll.service` solo quando ha scritto un nuovo certificato. `state/enroll` non è nel
backup: un ripristino o una clonazione lo emette di nuovo. I comandi contengono lo SHA-256
della CA, quindi non dipendono né da Traefik, né dal suo certificato, né da Let's Encrypt.

I comandi scaricano `enroll.sh` e `enroll.ps1` da questo repository, al tag della release o al
commit della build. Un branch si sposta e viene eliminato dopo il merge.

## Backup e ripristino

`module-dump-state` esegue il dump del database prima di ogni backup Restic, e
`module-cleanup-state` rimuove il dump dopo. Un database fermo fa fallire il backup invece di
salvarne uno senza dati. Un modulo mai configurato non ha un database e il backup viene
eseguito senza dump.

Il ripristino carica il dump in un nuovo volume `pgdata` con un container PostgreSQL
temporaneo, poi esegue configure-module con le impostazioni ripristinate. Un backup con
certificati e senza dump viene rifiutato: quegli agenti andrebbero persi.

Ripristino e clonazione mantengono la porta NATS. Quando un'altra istanza del nodo la occupa,
il modulo non si avvia e registra un avviso nel log. Un clone sullo stesso nodo viene anche
rimosso dall'elenco delle unità e dei timer che il core abilita, così non contende mai la porta
all'origine.

La coppia di chiavi RustDesk è nel backup. Un ripristino o una clonazione mantiene il proprio
blocco RustDesk quando è libero, altrimenti passa al successivo blocco libero.

Un clone senza route, perché l'host appartiene all'origine, non è bloccato dai propri agenti:
quegli agenti comunicano con l'origine.

## Azioni

| Azione | Scopo |
|---|---|
| `create-module` | genera la password del database e la chiave JWT della console |
| `configure-module` | convalida, salva, apre il firewall, certificati, route, avvio, applicazione |
| `get-configuration` | impostazioni, numero di agenti, stato del blocco e della route per l'interfaccia |
| `add-computer` | dichiara un computer, restituisce i suoi comandi di installazione |
| `list-computers` | computer con il loro stato e l'agente con lo stesso nome host |
| `reissue-computer` | nuovo token e comandi di installazione per un computer |
| `revoke-computer` | revoca il certificato di un computer, riavvia NATS |
| `remove-computer` | revoca e dimentica un computer |
| `restore-module` | copia le impostazioni, carica il dump, configura |
| `clone-module` | configura, oppure resta fermo quando la porta NATS è occupata |
| `destroy-module` | chiude le porte NATS, di registrazione e RustDesk, rilascia il dominio utenti |

I passi di `configure-module`:

```mermaid
flowchart LR
    V["01-05<br/>validate host, port,<br/>settings, domain, lock"] --> S["10save"] --> F["20firewall"] --> C["30certificates"] --> O["70ocsp_route"] --> ST["80start_services"] --> AP["90apply"] --> R["95route"]
```

La route della console viene per ultima: un certificato Let's Encrypt rifiutato fa fallire
l'azione solo dopo che i servizi sono in esecuzione.
