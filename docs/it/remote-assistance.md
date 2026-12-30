# Assistenza remota

[English](../remote-assistance.md) · [Français](../fr/remote-assistance.md) · [Español](../es/remote-assistance.md) · **Italiano** · [Deutsch](../de/remote-assistance.md)

OpenUEM offre due modi per aprire lo schermo di un computer. RustDesk è il più semplice con
questo modulo: nessun certificato da importare, nessun nome DNS per computer e nessuna porta in
ingresso sui computer. VNC richiede tutti e tre.

## RustDesk

Il modulo può eseguire un server ID e un relay RustDesk. Attivare Server RustDesk nelle
Impostazioni, nella sua sezione dedicata, e salvare. Il modulo scrive l'indirizzo del server e
la sua chiave nelle impostazioni globali di RustDesk della console. L'amministratore non digita
nulla nella console.

```mermaid
flowchart LR
    A["Admin computer<br/>RustDesk client"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    C["Computer<br/>RustDesk client<br/>openuem-agent"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    subgraph NS8
        S["rustdesk-app<br/>hbbs and hbbr"]
    end
```

Il server usa un blocco di porte fisse attorno a una porta base P, 11116 per impostazione
predefinita. hbbs è in ascolto su P-1, P e P+2 in TCP e su P in UDP. hbbr è in ascolto su P+1
e P+3. Il nodo le apre tutte nel firewall. P+2 e P+3 sono le porte WebSocket, per ora
inutilizzate.

Il blocco resta sotto 20000, fuori dall'intervallo dell'allocatore di porte di NS8. La prima
volta, il modulo prende il primo blocco libero a partire da 11116, a passi di 5. Il
salvataggio viene rifiutato quando una porta del blocco è in uso sul nodo, per esempio da
un'altra istanza di OpenUEM o da ns8-rustdesk, e l'errore propone il successivo blocco libero.
La porta base può cambiare in qualsiasi momento: la console invia l'indirizzo del server al
computer a ogni sessione.

Installare il client RustDesk:

- su ogni computer. Quando RustDesk è attivo, i comandi di registrazione della pagina Agenti lo
  installano insieme all'agente (`--rustdesk` per Linux, `-RustDesk` per Windows). L'agente
  configura RustDesk ma non lo installa.
- una volta sul computer dell'amministratore, da <https://rustdesk.com/download>. Il
  collegamento della console gli fornisce il server e la chiave. Si possono anche inserire il
  server ID, il server relay e la chiave mostrati nella pagina Agenti, in Impostazioni, Rete,
  Server ID/Relay del client.

I computer e il computer dell'amministratore devono raggiungere le porte TCP e UDP del blocco.
Una rete che consente in uscita solo le porte 80 e 443 blocca RustDesk.

La console 0.12.0 inserisce la chiave nel collegamento `rustdesk://` senza codificarla, e il
client legge un `+` come uno spazio
([open-uem/openuem-console#508](https://github.com/open-uem/openuem-console/issues/508)).
Il modulo crea una chiave senza `+` per evitarlo. La chiave è nel backup.

Disattivando RustDesk si arresta il server, si chiudono le porte e si rimuovono le
impostazioni globali di RustDesk scritte dal modulo. Un'impostazione di RustDesk salvata per un
tenant nella console ha la precedenza su quella globale.

## VNC

Il browser dell'amministratore si collega direttamente all'agente tramite VNC. NS8 non si trova
sul percorso.

```mermaid
flowchart LR
    B[Admin browser] -- "https://host/<br/>console" --> NS8["NS8<br/>OpenUEM console"]
    B -- "wss://computer.domain:1443/ws<br/>certificate of the OpenUEM CA" --> P
    NS8 -- "SFTP :2022" --> P
    subgraph PC[Computer]
        P["openuem-agent<br/>VNC proxy"] --> V["VNC server<br/>x11vnc, TightVNC"]
    end
```

Devono essere vere quattro condizioni:

1. L'agente è ammesso nella console, quindi ha il certificato che cifra VNC.
2. Un server VNC è installato sul computer.
3. `<computer>.<DNS domain>` si risolve dal computer dell'amministratore, e la porta 1443 del
   computer è aperta.
4. Il browser dell'amministratore si fida della CA di OpenUEM.

## Dominio DNS dei computer

La console apre `<computer>.<DNS domain>`. Il dominio DNS è un'impostazione del modulo, nelle
Impostazioni, nella sezione Valori dei certificati. Se vuoto, è l'host della console senza la
prima etichetta: `uem.example.org` dà `example.org`.

Il nome viene scritto anche nel certificato dell'agente al momento dell'ammissione. Dopo una
modifica, rigenerare nella console i certificati degli agenti ammessi. Il modulo rifiuta la
modifica finché ci sono agenti registrati.

Un computer Linux può comunicare il proprio nome completo, per esempio `PC1.EXAMPLE.ORG`. La
console aggiunge allora di nuovo il dominio DNS e apre `pc1.example.org.example.org`. Assegnare
al computer un nome host breve, oppure aggiungere quel nome al DNS.

Un record DNS jolly, come `*.example.org`, risponde per tutti i computer con lo stesso
indirizzo. Aggiungere un record per ogni computer, oppure una riga in `/etc/hosts` sul computer
dell'amministratore.

## Server VNC

### Linux

Il pacchetto dell'agente installa x11vnc. Sul computer deve essere aperta una sessione grafica.

### Windows

L'agente funziona con TightVNC, UltraVNC o TigerVNC winvnc. OpenUEM consiglia TightVNC, solo il
server, non come servizio:

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` con `/quiet` non stampa nulla, anche quando il file manca: controllare il codice di
uscita, 0 significa installato. L'agente comunica il server VNC al successivo invio dei dati,
da cui il riavvio.

## Fidarsi della CA di OpenUEM

Il browser apre il proxy VNC tramite un websocket. Un websocket non mostra alcun avviso sul
certificato: quando il browser non si fida del certificato del computer, chiude la connessione
senza dire nulla.

Il modo rapido: aprire una volta `https://<computer>.<DNS domain>:1443/` e accettare il
certificato. Il browser riutilizza quell'eccezione per il websocket. Va persa al riavvio del
browser ed è necessaria per ogni computer.

Il modo duraturo: importare una volta la CA di OpenUEM. Si trova nella pagina Agenti e
all'indirizzo `https://<host>/enroll/ca.cer`.

Su Linux, Chrome legge l'archivio CA utente di NSS (`certutil` è in `nss-tools` o
`libnss3-tools`):

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox ha un proprio archivio: Impostazioni, Privacy e sicurezza, Certificati, Autorità,
Importa, e selezionare "Dai fiducia a questa CA per l’identificazione di siti web".

Su Windows, dopo aver scaricato il file dalla pagina Agenti:

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Riavviare il browser dopo l'importazione.

## Connettersi

Ogni clic su Connect (Connetti) crea un nuovo PIN sul computer. Digitare il PIN mostrato dopo
l'ultimo clic.

## Risoluzione dei problemi

Aprire `https://<computer>.<DNS domain>:1443/` nel browser che apre la console, mentre è aperta
una sessione. Il proxy VNC è in ascolto solo in quel momento.

- Una pagina con `{"message":"Not Found"}` e nessun avviso sul certificato: il nome si risolve
  e la CA è attendibile.
- Un avviso sul certificato: la CA non è importata. Accettarlo lì per questa sessione, oppure
  importare la CA.
- Un errore di nome o di connessione: DNS o firewall.

Da un computer Windows dell'amministratore, controllare la porta durante una sessione:

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

Se VNC fallisce con "Wrong authentication or server could not be reached" anche con un PIN
nuovo, un `tvnserver` di una sessione precedente potrebbe essere ancora in esecuzione con la
vecchia password. L'agente non sempre lo arresta. Controllare l'ora di avvio, arrestarlo, poi
fare di nuovo clic su Connect:

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

Sul nodo NS8, `vnc` e `vnc_proxy_port` della tabella agents mostrano ciò che ogni agente ha
comunicato. Vedere la [guida per l'amministratore](admin-guide.md#sul-nodo-ns8).
