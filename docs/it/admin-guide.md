# Guida per l'amministratore

[English](../admin-guide.md) · [Français](../fr/admin-guide.md) · [Español](../es/admin-guide.md) · **Italiano** · [Deutsch](../de/admin-guide.md)

Questa guida è per l'amministratore NS8 che gestisce il modulo e registra i computer.
L'assistenza remota ha una propria [guida](remote-assistance.md). Il funzionamento interno del
modulo è descritto in [architettura](architecture.md).

Gli esempi usano l'istanza `openuem1`.

## Installazione

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

L'output del comando restituisce il nome dell'istanza, per esempio `openuem1`.

## Pagine del modulo

**Stato** mostra i servizi, il numero di agenti registrati, un collegamento alla console, le
immagini e i volumi.

**Agenti** mostra l'indirizzo NATS degli agenti, l'elenco dei computer con i relativi comandi
di installazione per Linux e Windows, e il server ID RustDesk, il server relay e la chiave da
inserire nel client RustDesk del computer dell'amministratore. Contiene anche il collegamento
al certificato CA di OpenUEM, per l'assistenza remota nel browser.

**Impostazioni** è suddivisa in sezioni, ciascuna con il proprio pulsante Salva: Console (host
e Let's Encrypt), Amministratore (password), single sign-on, assistenza remota con RustDesk
(vedere [assistenza remota](remote-assistance.md#rustdesk)), Notifiche (indirizzo del
mittente) e Valori dei certificati (porta NATS, organizzazione, paese e dominio DNS dei
computer). Un pulsante Salva modifica solo i valori della propria sezione. Le altre sezioni
conservano quanto digitato.

Il lavoro quotidiano sui computer si svolge nella console OpenUEM, all'indirizzo
`https://<host>/`.

## Prima configurazione

Su una nuova istanza, **Impostazioni** mostra solo Console, Valori dei certificati e
Amministratore, con un solo pulsante Salva. Il single sign-on, RustDesk e le Notifiche
compaiono dopo il primo salvataggio. Un avviso segnala che il nome host, la porta NATS,
l'organizzazione, il paese e il dominio DNS dei computer non possono cambiare una volta
registrato un computer, quindi sceglierli con attenzione.

Dalla riga di comando, inviare almeno `host`, `admin_password`, `org_name` e `org_country`:

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Le chiamate successive inviano solo i campi da modificare. Una richiesta senza `host` mantiene
quello salvato.

Let's Encrypt richiede per `host` un nome di dominio pubblico valido, che punti al nodo.
Impostare `lets_encrypt` a `true` solo in questo caso, altrimenti la richiesta del certificato
fallisce. Senza di esso, Traefik fornisce un certificato autofirmato. La registrazione non ne
dipende: ha una propria porta e un proprio certificato, vedere
[Registrare gli agenti](#registrare-gli-agenti).

La password dell'amministratore è la password dell'account locale `openuem` della console.
Richiede da 12 a 64 caratteri, con una lettera maiuscola, una lettera minuscola, una cifra e
uno tra `. , _ + : @ % ^ = ~ -`. Nessun altro simbolo è consentito. Lasciandola vuota si
mantiene quella attuale.

### Campi scritti nei certificati

Il primo salvataggio crea la CA di OpenUEM e i certificati di tutti i servizi e degli agenti.
Questi campi vi sono scritti:

| Campo | Predefinito | Usato per |
|---|---|---|
| `host` | nessuno | console, nome del server NATS, URL OCSP `http://<host>/ocsp` |
| `nats_port` | 4433, o la successiva porta libera | porta pubblica a cui si collegano gli agenti |
| `org_name` | `OpenUEM` | organizzazione dei certificati |
| `org_country` | nessuno | due lettere maiuscole, per esempio `FR` |
| `org_province`, `org_locality`, `org_address` | vuoto | resto del soggetto del certificato |
| `agents_domain` | l'host senza la prima etichetta | nome di ogni computer per l'assistenza remota |

I campi dell'organizzazione rifiutano `, " ' \ = + < > ; #`: finiscono nell'elenco di
autorizzazione di NATS.

Sceglierli prima del primo agente. Finché ci sono agenti registrati, il modulo rifiuta di
modificarli, poiché ogni agente perderebbe la connessione. Le Impostazioni li mostrano allora
bloccati. Prima del primo agente, una modifica crea di nuovo tutti i certificati.

La porta NATS deve essere fuori dall'intervallo dell'allocatore di porte di NS8, da 20000 a
45000, e non usata da un altro modulo o processo sul nodo. Il modulo la apre nel firewall.

### Firewall

I computer raggiungono due porte TCP del nodo: la porta NATS e la porta di registrazione. Il
modulo le apre entrambe nel firewall. La porta di registrazione è scelta dal modulo, a partire
da 4434, e non è mostrata nelle Impostazioni. Leggerla nell'ambiente dell'istanza, oppure nel
`--port` di un comando di installazione:

```sh
runagent -m openuem1 env | grep ENROLL_PORT
```

Una rete che consente in uscita solo la porta 443 blocca la registrazione. Aprire la porta di
registrazione verso il nodo.

### Single sign-on

Scegliere nelle Impostazioni un dominio utenti NS8 e un gruppo di accesso. Possono accedere
solo i membri di quel gruppo, e ciascuno di essi ottiene il controllo completo di tutti i
computer. Il gruppo è obbligatorio: senza di esso, ogni utente del dominio otterrebbe quel
controllo.

```sh
api-cli run module/openuem1/configure-module --data '{"user_domain": "example.org", "access_group": "uem-admins"}'
```

La console mostra quindi un pulsante di single sign-on accanto all'accesso locale. Passa da Dex
all'indirizzo `https://<host>/dex`, che verifica l'utente e il gruppo nel dominio utenti. Al
primo accesso viene creato un account in OpenUEM.

L'account locale `openuem` continua a funzionare. Se il dominio utenti viene rimosso, il single
sign-on si disattiva e rimane solo l'account locale. Inviare un `user_domain` vuoto per
disattivarlo.

### Posta

OpenUEM invia le notifiche tramite lo smarthost del cluster. Il modulo copia le impostazioni
dello smarthost in OpenUEM a ogni salvataggio e ogni volta che lo smarthost cambia. Senza uno
smarthost, non parte alcuna email e le Impostazioni mostrano un avviso.

Il mittente è `noreply@<host>`, a meno che sia impostato `mail_from`.

## Registrare gli agenti

Aprire la pagina **Agenti** e fare clic su **Aggiungi computer**. Indicare il nome host del
computer e una descrizione facoltativa. Il modulo mostra i comandi di installazione una sola
volta. Contengono un token che funziona una sola volta e scade dopo 24 ore.

Alla registrazione il modulo firma un nuovo certificato solo per questo computer. Il token è
quindi consumato. Non conservare i comandi in uno script, in un ticket o in una chat: chiunque
li esegua per primo ottiene il certificato.

La pagina collega un computer al suo agente tramite il nome host. Usare il nome che il computer
comunica, breve o completo: viene confrontata solo la prima etichetta.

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

Eseguire il comando in una shell come root. Lo script installa il pacchetto deb o rpm
`openuem-agent`, con EPEL su Enterprise Linux. Scrive i certificati in
`/etc/openuem-agent/certificates`, imposta il server NATS, la porta 1443 del proxy VNC e la
porta SFTP 2022, e apre entrambe le porte in firewalld o ufw.

### Windows

Eseguire il comando in PowerShell come amministratore. Lo script scarica il programma di
installazione dell'agente e lo esegue con i certificati e le stesse porte.

### Porta e certificato di registrazione

La registrazione non passa da Traefik. I computer la raggiungono con TLS sulla porta di
registrazione, vedere [Firewall](#firewall). Il suo certificato è firmato dalla CA di OpenUEM
per l'host. Il modulo lo emette di nuovo quando cambia l'host e dopo un ripristino o una
clonazione. Il certificato dura 825 giorni. Un controllo giornaliero lo rinnova quando mancano
meno di 60 giorni, poi riavvia il servizio di registrazione. Ogni avvio del servizio esegue lo
stesso controllo. Per rinnovarlo subito, eseguire:

```sh
runagent -m openuem1 systemctl --user restart openuem-enroll
```

Il comando contiene l'impronta SHA-256 della CA di OpenUEM. Lo script scarica la CA dalla porta
di registrazione, verifica l'impronta, poi si fida solo di quella CA. Let's Encrypt, un riavvio
o una reinstallazione di Traefik non cambiano nulla: i comandi continuano a funzionare fino
alla scadenza del token.

Lo script si ferma prima di installare qualsiasi cosa quando:

- la CA non corrisponde al comando: "the CA of host:port does not match the install command".
  Il comando è stato creato da un'altra istanza, oppure i certificati sono stati creati di
  nuovo;
- il certificato del server non è valido per l'host o non è firmato dalla CA: "the certificate
  of host:port is not valid for host or not signed by the OpenUEM CA". Il nome host del comando
  porta a un altro server;
- la porta non risponde: "port N of host is not reachable, check the firewall".

I comandi mostrati prima dell'aggiornamento che ha spostato la registrazione su una porta
propria non funzionano più: restituiscono "the token was refused". Creare nuovi comandi con
**Nuovi comandi di installazione** nel menu del computer.

### Gestire i computer

Ogni computer ha uno stato. **In attesa di installazione** significa che il token non è ancora
stato usato. **Registrato** significa che il computer ha il suo certificato. **Token scaduto**
significa che il token non è stato usato in tempo. **Revocato** significa che il certificato
non funziona più.

Il menu di un computer offre tre azioni:

- **Nuovi comandi di installazione** crea un nuovo token. Usarlo quando il token è scaduto, i
  comandi sono andati persi o il computer è stato reinstallato. Il certificato attuale resta
  valido finché il computer non si registra con il nuovo token, poi viene revocato.
- **Revoca** revoca subito il certificato. Il modulo riavvia NATS, quindi l'agente di questo
  computer viene scollegato e tutti gli altri agenti si riconnettono entro pochi secondi.
- **Rimuovi** revoca il certificato e rimuove il computer dall'elenco. L'agente resta nella
  console OpenUEM: eliminarlo anche lì.

### Agenti registrati con il certificato condiviso

Le versioni precedenti del modulo assegnavano a tutti gli agenti lo stesso certificato. Questi
agenti continuano a funzionare. La pagina Agenti li elenca come agenti senza computer. Per
assegnare a uno di essi un proprio certificato, aggiungere un computer con lo stesso nome host
ed eseguire su di esso i relativi comandi. Lo script sostituisce il certificato e riavvia
l'agente.

### Ammettere l'agente

Ogni nuovo agente compare nella console, nella pagina Agents (Agenti). Aprire il suo menu `...`
e fare clic su Admit (Ammetti). L'ammissione invia all'agente il certificato che cifra VNC.
Senza di esso, l'assistenza remota resta disattivata. L'agente invia i dati ogni 60 minuti:
riavviarlo per vedere subito la modifica.

## Backup, ripristino e clonazione

Il backup del modulo contiene i segreti, i certificati, la chiave RustDesk e un dump del
database di OpenUEM. Il dump viene creato a ogni backup e rimosso al termine. Il modulo deve
essere in esecuzione durante il backup, altrimenti il backup fallisce.

L'elenco dei computer è nel backup, con il numero di serie di ogni certificato. I token di
registrazione non sono nel backup e non vengono clonati. Un'istanza ripristinata o clonata non
accetta mai un token dell'origine: creare nuovi comandi per i computer ancora in attesa di
installazione. La porta di registrazione viene scelta di nuovo sul nodo di destinazione e può
cambiare, il che non interrompe nulla, poiché i vecchi comandi non sono comunque più validi.

Un ripristino o una clonazione producono una copia completa: stesso host, stessi certificati, stesso
database. La copia elenca i computer dell'origine e il suo database contiene gli stessi agenti.

### Ripristino

Usare un ripristino dopo un guasto, con lo stesso host. Un ripristino recupera i certificati e
il database. Gli agenti si riconnettono quando il nome host porta al nuovo nodo e la porta NATS
è aperta su di esso. La porta NATS resta la stessa.

Se un'altra istanza sullo stesso nodo occupa quella porta NATS, l'istanza ripristinata non si
avvia. Rimuovere l'altra istanza, poi salvare le Impostazioni di quella ripristinata.

### Clonazione

Usare una clonazione per spostare l'istanza su un altro nodo, con lo stesso host. Il clone si
avvia subito sul nodo di destinazione. Rimuovere l'origine e far puntare il nome host al nodo
di destinazione: gli agenti seguono, poiché i certificati e la porta NATS sono gli stessi.
Creare di nuovo sul clone i comandi di installazione, per i computer ancora in attesa di
installazione.

Sullo stesso nodo, l'origine occupa la porta NATS e il clone resta fermo. Rimuovere l'origine,
poi salvare le Impostazioni del clone per avviarlo.

### Una copia con un altro host

L'host, l'organizzazione, la porta NATS e il dominio dei computer sono bloccati finché il
database della copia contiene agenti registrati. Gli agenti dell'origine contano, quindi
un'istanza ripristinata o clonata rifiuta un nuovo host con lo stesso errore dell'origine.

Il blocco non si applica a un clone sullo stesso nodo mentre l'origine è ancora in esecuzione:
il clone non ha alcuna route e l'host porta all'origine. Salvare le Impostazioni di quel clone
con un nuovo host e una porta NATS libera. Su un altro nodo, e dopo un ripristino, il blocco si
applica. La rimozione o la revoca di un computer non lo sblocca: queste azioni modificano
l'elenco dei computer di NS8 e l'elenco delle revoche, non gli agenti nel database. Nessuna
azione del modulo svuota quella tabella. Per avere un'istanza separata con un altro host,
installare invece una nuova istanza.

Un nuovo host, o qualsiasi altro campo bloccato, crea sulla copia una nuova CA e nuovi
certificati. Gli agenti dell'origine non si fidano di quella CA e restano con l'origine. Un
computer registrato sulla copia prima della modifica deve essere registrato di nuovo con nuovi
comandi di installazione.

Un ripristino, una clonazione e uno spostamento disattivano Let's Encrypt, perché il DNS
potrebbe puntare ancora al vecchio nodo. Riattivarlo nelle Impostazioni quando il nome host
punta a quello nuovo.

## Aggiornamento

Un aggiornamento riavvia tutti i container e applica di nuovo le impostazioni, nel caso in cui
la console abbia modificato lo schema del proprio database.

Il primo aggiornamento con la porta di registrazione la sceglie, la apre nel firewall e avvia
su di essa il server di registrazione, senza un nuovo salvataggio delle Impostazioni. Gli
agenti registrati continuano a funzionare.

## Disinstallazione

```sh
remove-module --no-preserve openuem1
```

Il modulo chiude le porte NATS, di registrazione e RustDesk e rilascia il dominio utenti. Gli
agenti restano installati sui computer e tentano di riconnettersi. Rimuoverli a mano dai
computer.

## Risoluzione dei problemi

L'agente invia i dati ogni 60 minuti. Riavviarlo per forzare un invio dopo una modifica.

### Sul nodo NS8

Elencare gli agenti e ciò che hanno comunicato:

```sh
runagent -m openuem1 podman exec postgres-app psql -U openuem -d openuem -Atc \
    "select hostname, agent_status, certificate_ready, vnc, vnc_proxy_port, sftp_port, ip from agents"
```

`certificate_ready` resta `f` finché l'agente non è stato ammesso e non ha eseguito un nuovo
invio.

Controllare i servizi e la configurazione:

```sh
runagent -m openuem1 systemctl --user list-units --all "*.service"
api-cli run module/openuem1/get-configuration
```

Leggere i log dell'istanza:

```sh
journalctl _UID=$(id -u openuem1) --since -1h | grep -iE "error|cert"
```

Controllare la porta di registrazione da un computer. Scaricare la CA, poi inviare un token
fittizio con quella CA come unica fonte attendibile. Si deve ottenere 404:

```sh
curl -sk -o ca.cer https://<host>:<port>/ca.cer
curl -s --cacert ca.cer -o /dev/null -w "%{http_code}\n" https://<host>:<port>/AAAAAAAAAAAAAAAAAAAAAAAA
```

`000` con un errore di certificato significa che il nome host non corrisponde al certificato.
Un timeout significa che la porta è chiusa tra il computer e il nodo.

Controllare che la console raggiunga la porta SFTP di un agente:

```sh
runagent -m openuem1 podman exec postgres-app bash -c "timeout 5 bash -c '</dev/tcp/<agent ip>/2022' && echo ok"
```

### Su un computer Linux

```sh
systemctl status openuem-agent openuem-agent-updater
journalctl -u openuem-agent --since -1h
ls /etc/openuem-agent/certificates
grep -E "NATSServers|VNCProxyPort|SFTPPort" /etc/openuem-agent/openuem.ini
ss -ltnp | grep openuem-agent
firewall-cmd --list-ports
systemctl restart openuem-agent
```

`server.cer` e `server.key` compaiono in `certificates/` dopo l'ammissione.
Il proxy VNC è in ascolto sulla 1443 solo mentre è aperta una sessione. SFTP è sempre in
ascolto sulla 2022.

Se l'agente fallisce con `status=216/GROUP`, manca il gruppo. L'RPM non lo crea:

```sh
groupadd -r openuem-agent
chgrp -R openuem-agent /etc/openuem-agent
systemctl restart openuem-agent openuem-agent-updater
```

### Su un computer Windows

Eseguire PowerShell come amministratore. Altrimenti, la cartella dei certificati e il servizio
restituiscono un accesso negato.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

Se la registrazione fallisce con "the underlying connection was closed", il comando scarica un
vecchio `enroll.ps1`. Aggiornare l'istanza e mostrare di nuovo i comandi.

I problemi di assistenza remota sono trattati nella relativa
[guida](remote-assistance.md#risoluzione-dei-problemi).
