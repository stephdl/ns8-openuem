# Architecture

[English](../architecture.md) · **Français** · [Español](../es/architecture.md) · [Italiano](../it/architecture.md) · [Deutsch](../de/architecture.md)

Le fonctionnement interne de ns8-openuem. Pour l'utilisation quotidienne du module, consultez
le [guide de l'administrateur](admin-guide.md).

## Réseau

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

Le module demande à NS8 quatre ports TCP locaux, dans cet ordre : console, OCSP, Dex,
enrôlement. Ils n'écoutent que sur 127.0.0.1, et Traefik route vers eux :

| Route | Cible | Remarques |
|---|---|---|
| `https://<host>/` | console | HTTPS avec un certificat de la CA OpenUEM que Traefik ne vérifie pas |
| `https://<host>/dex` | Dex | seulement quand l'authentification unique est activée |
| `https://<host>/enroll` | serveur d'enrôlement | préfixe retiré, sert uniquement `ca.cer` |
| `http://<host>/ocsp` | répondeur OCSP | HTTP simple, comme tout répondeur OCSP |

NATS est le seul port public du pod quand RustDesk est désactivé. C'est un paramètre du module,
4433 par défaut, qui ne vient pas de l'allocateur de NS8. Le port NATS d'une seconde instance
sur le nœud commence au port libre suivant. Le port doit rester hors de la plage de
l'allocateur, de 20000 à 45000.

Le serveur d'enrôlement, hors du pod, a son propre port TCP public, ENROLL_PORT. Il est choisi
de la même façon, à partir de 4434, et n'apparaît pas dans les Paramètres. configure-module le
déplace quand il est pris par une autre instance OpenUEM, par le port NATS ou par le bloc
RustDesk : l'administrateur ne reçoit jamais d'erreur à ce sujet. Une restauration ne le copie
pas. Le nœud cible le choisit donc à nouveau. Le service de pare-feu de l'instance ouvre le
port NATS, le port d'enrôlement et le bloc RustDesk.

Quand RustDesk est activé, le pod publie aussi le bloc RustDesk : de P-1 à P+3 en TCP et P en
UDP, 11116 par défaut. L'allocateur de NS8 ne peut pas le fournir : hbbs a besoin d'un port UDP
de même numéro que son port TCP principal, et l'allocateur attribue les ports TCP et UDP
séparément. Le bloc reste sous 20000. configure-module refuse un bloc dont un port est utilisé
par une autre instance OpenUEM, par le port NATS ou par un processus du nœud, et propose le
bloc libre suivant. Les ports sont publiés à la création du pod : activer ou désactiver
RustDesk, ou changer le port de base, recrée le pod.

NATS vérifie le statut OCSP de chaque certificat client à l'adresse `http://<host>/ocsp`. Dans
le pod, le nom d'hôte mène à Dex. NATS passe donc par le Traefik du nœud comme proxy HTTP,
joint à `cluster-localnode`. L'action de configuration attend la route OCSP avant de démarrer
les services : tant qu'elle n'existe pas, NATS refuse tous les clients.

Le pod utilise le réseau pasta par défaut. NATS journalise donc l'adresse réelle des agents. Les
services du nœud, ldapproxy, le smarthost et Traefik, sont joints à `cluster-localnode`.

## Conteneurs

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

Chaque unité est liée à `openuem.service`. Chaque unité attend celle dont elle a besoin :
PostgreSQL doit accepter les connexions, et le répondeur OCSP doit répondre à son test de santé
avant le démarrage de NATS.

`openuem-certs` exécute le script `create-certs.sh` de l'image cert-manager. Il ne crée que les
certificats manquants, puis écrit la configuration de NATS. La connexion par certificat est
désactivée. Le script ne crée donc jamais le certificat administrateur. Il ajoute
`ocsp_cache: { type: none }` à la configuration de NATS : par défaut, NATS garde chaque réponse
OCSP pendant un jour. Un certificat révoqué pourrait donc encore se connecter.

Le worker cert-manager utilise la clé de la CA pour signer le certificat VNC de chaque agent
admis. Le serveur d'enrôlement l'utilise à travers un conteneur cert-manager de courte durée
pour signer les certificats des agents.

`openuem-restart` démarre le pod, ou redémarre toutes les unités quand une valeur lue par les
unités a changé. systemd ne redémarre pas de lui-même les unités filles du pod. Le script les
liste donc toutes.

## État du module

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

Les paramètres non secrets sont dans `state/environment`, lu par les unités systemd. La base de
données, NATS JetStream et Dex gardent leurs données dans des volumes podman : `pgdata`,
`jetstream` et `dex-data`. Seule la base de données va dans la sauvegarde, sous forme d'export.

`openuem-apply-config` écrit les réglages NS8 dans la base de données d'OpenUEM. Il attend la
console, qui crée ses tables et le compte `openuem` au premier démarrage. Ensuite, il désactive
la connexion par certificat et l'auto-inscription, définit le mot de passe administrateur sous
forme de hachage argon2id, copie le smarthost, écrit le serveur RustDesk dans la ligne globale
de `rustdesks`, et configure l'authentification unique. Il s'exécute sous un verrou :
configure-module, la mise à jour et les deux événements peuvent l'appeler en même temps.

## Certificats

`certs-signature.json` conserve l'hôte et les champs de l'organisation écrits dans les
certificats. À chaque configuration, un changement de ces champs sans aucun agent supprime tous
les certificats : `openuem-certs` les recrée au démarrage suivant. Avec des agents, la
validation refuse le changement. Le port NATS et le domaine DNS des ordinateurs sont
verrouillés de la même façon.

Le module compte les agents dans la base de données. Quand la base de données ne répond pas, le
nombre est inconnu et le changement est aussi refusé : un nombre faux supprimerait la CA
d'agents enrôlés.

Dex reçoit son propre certificat auto-signé pour l'hôte. Dans le pod, le nom d'hôte mène à
127.0.0.2, où Dex répond sur 443. La console fait confiance à ce certificat et atteint
l'émetteur sans Let's Encrypt.

## Enrôlement

Chaque ordinateur reçoit son propre certificat d'agent, signé à l'enrôlement. L'administrateur
déclare d'abord l'ordinateur. Ses commandes d'installation contiennent un token à usage unique,
pas un certificat.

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

NATS associe un client à ses permissions par le sujet du certificat. Tous les certificats
d'agent ont le sujet `CN=OpenUEM Agent,OU=agent,...`. Ils reçoivent donc les permissions
d'agent. L'agent lui-même ne lit pas son certificat : il se contente de charger `agent.cer` et
`agent.key`.

Le token est consommé avant la signature. Deux requêtes avec le même token ne peuvent donc pas
obtenir toutes les deux un certificat. Quand la signature échoue, par exemple avec le pod
arrêté, le serveur répond 503 et rend le token. La signature prend environ deux secondes.

`computers.json` contient les ordinateurs et le numéro de série de leur certificat actuel. Il
est sauvegardé, car les numéros de série correspondent à la table `certificates` de la base de
données. La table des tokens, `secrets/enroll-tokens.json`, ne contient que les empreintes
SHA-256 des tokens et l'ordinateur auquel chacun appartient. Elle est exclue de la sauvegarde
et du clonage. Une seule réponse, 404, couvre tous les tokens refusés. Le serveur journalise
l'adresse du client et le statut, jamais le chemin, puisqu'il contient le token.

Le core garde la sortie des tâches dans Redis pendant des heures. L'interface envoie une clé
publique avec `add-computer` et `reissue-computer`, et les commandes reviennent chiffrées pour
le navigateur, avec RSA-OAEP enveloppant une clé AES-GCM. Sans clé, comme avec `api-cli`, la
sortie est en clair.

### Révocation

`revoke-computer` et `remove-computer` ajoutent le numéro de série à la table `revocations`. Le
répondeur OCSP lit cette table, et NATS l'interroge à chaque connexion. NATS ne vérifie un
certificat que lorsque le client se connecte. L'action redémarre donc ensuite `nats-app` seul,
avec `--job-mode=ignore-dependencies` : un redémarrage simple remonte le `Requires=` de
`openuem.service` et redémarre tout le pod. Les autres agents se reconnectent aussitôt.

`reissue-computer` crée un nouveau token et conserve le certificat actuel. Quand l'ordinateur
s'enrôle à nouveau, son ancien numéro de série est révoqué comme remplacé, sans redémarrage de
NATS : l'agent redémarre de toute façon avec son nouveau certificat. Révoquez d'abord pour
couper un ordinateur dont la clé a peut-être été volée.

Le lien entre un ordinateur et son agent est le nom d'hôte, premier label seulement, comparé
sans tenir compte de la casse. L'agent crée son UUID après l'enrôlement et le certificat ne le
contient pas.

Quand les champs du certificat changent sans aucun agent, la CA est recréée. Les numéros de
série des ordinateurs ne sont alors plus valables : le module les efface et abandonne les
tokens en attente.

`GET /enroll/ca.cer` est public : le navigateur de l'administrateur a besoin de la CA pour
l'assistance à distance. La route Traefik ne sert rien d'autre. Un token envoyé à cette
adresse, par une commande créée avant l'existence du port d'enrôlement, reçoit 404.

Le port d'enrôlement a un certificat signé par la CA OpenUEM pour l'hôte, dans `state/enroll`.
`openuem-enroll.service` le vérifie avant chaque démarrage et en émet un nouveau quand l'hôte a
changé, que la CA a été recréée, ou qu'il reste moins de 60 jours.
`openuem-enroll-renew.timer` effectue la même vérification chaque jour et ne redémarre
`openuem-enroll.service` que lorsqu'il a écrit un nouveau certificat. `state/enroll` n'est pas
dans la sauvegarde : une restauration ou un clonage l'émet à nouveau. Les commandes contiennent
l'empreinte SHA-256 de la CA. Elles ne dépendent donc ni de Traefik, ni de son certificat, ni
de Let's Encrypt.

Les commandes téléchargent `enroll.sh` et `enroll.ps1` depuis ce dépôt, au tag de la release ou
au commit du build. Une branche évolue et est supprimée après le merge.

## Sauvegarde et restauration

`module-dump-state` exporte la base de données avant chaque sauvegarde Restic, et
`module-cleanup-state` supprime l'export après celle-ci. Une base de données arrêtée fait
échouer la sauvegarde au lieu d'en enregistrer une sans données. Un module jamais configuré n'a
pas de base de données et est sauvegardé sans export.

La restauration charge l'export dans un nouveau volume `pgdata` avec un conteneur PostgreSQL
temporaire, puis lance configure-module avec les paramètres restaurés. Une sauvegarde avec des
certificats et sans export est refusée : ces agents seraient perdus.

La restauration et le clonage conservent le port NATS. Quand une autre instance du nœud
l'occupe, le module ne démarre pas et écrit un avertissement dans le journal. Un clone sur le
même nœud est aussi retiré de la liste des unités et des minuteries que le core active. Il ne
dispute donc jamais le port à la source.

La paire de clés RustDesk est dans la sauvegarde. Une restauration ou un clonage garde son bloc
RustDesk quand il est libre, sinon passe au bloc libre suivant.

Un clone sans route, parce que la source détient l'hôte, n'est pas verrouillé par ses agents :
ces agents communiquent avec la source.

## Actions

| Action | Rôle |
|---|---|
| `create-module` | génère le mot de passe de la base de données et la clé JWT de la console |
| `configure-module` | valide, enregistre, ouvre le pare-feu, certificats, routes, démarre, applique |
| `get-configuration` | paramètres, nombre d'agents, état du verrou et de la route pour l'interface |
| `add-computer` | déclare un ordinateur, renvoie ses commandes d'installation |
| `list-computers` | ordinateurs avec leur état et l'agent de même nom d'hôte |
| `reissue-computer` | nouveau token et nouvelles commandes d'installation pour un ordinateur |
| `revoke-computer` | révoque le certificat d'un ordinateur, redémarre NATS |
| `remove-computer` | révoque et oublie un ordinateur |
| `restore-module` | copie les paramètres, charge l'export, configure |
| `clone-module` | configure, ou reste arrêté quand le port NATS est pris |
| `destroy-module` | ferme les ports NATS, d'enrôlement et RustDesk, libère le domaine utilisateur |

Les étapes de `configure-module` :

```mermaid
flowchart LR
    V["01-05<br/>validate host, port,<br/>settings, domain, lock"] --> S["10save"] --> F["20firewall"] --> C["30certificates"] --> O["70ocsp_route"] --> ST["80start_services"] --> AP["90apply"] --> R["95route"]
```

La route de la console vient en dernier : un certificat Let's Encrypt refusé ne fait échouer
l'action qu'après le démarrage des services.
