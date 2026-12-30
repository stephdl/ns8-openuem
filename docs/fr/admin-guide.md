# Guide de l'administrateur

[English](../admin-guide.md) · **Français** · [Español](../es/admin-guide.md) · [Italiano](../it/admin-guide.md) · [Deutsch](../de/admin-guide.md)

Ce guide s'adresse à l'administrateur NS8 qui exploite le module et enrôle les ordinateurs.
L'assistance à distance a son propre [guide](remote-assistance.md). Le fonctionnement interne
du module est décrit dans [architecture](architecture.md).

Les exemples utilisent l'instance `openuem1`.

## Installation

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

La commande renvoie le nom de l'instance, par exemple `openuem1`.

## Pages du module

**État** affiche les services, le nombre d'agents enrôlés, un lien vers la console, les images
et les volumes.

**Agents** affiche l'adresse NATS des agents, la liste des ordinateurs avec leurs commandes
d'installation pour Linux et Windows, ainsi que le serveur ID RustDesk, le serveur relais et la
clé à saisir dans le client RustDesk de l'ordinateur de l'administrateur. La page donne aussi
un lien vers le certificat CA OpenUEM, pour l'assistance à distance dans le navigateur.

**Paramètres** est divisé en sections qui ont chacune leur propre bouton Enregistrer : Console
(hôte et Let's Encrypt), Administrateur (mot de passe), authentification unique, assistance à
distance avec RustDesk (voir [assistance à distance](remote-assistance.md#rustdesk)),
Notifications (adresse de l'expéditeur) et Valeurs des certificats (port NATS, organisation,
pays et domaine DNS des ordinateurs). Un enregistrement ne modifie que les valeurs de sa propre
section. Les autres sections gardent ce que vous avez saisi.

Le travail quotidien sur les ordinateurs se fait dans la console OpenUEM, à l'adresse
`https://<host>/`.

## Première configuration

Sur une nouvelle instance, **Paramètres** affiche uniquement Console, Valeurs des certificats
et Administrateur, avec un seul bouton Enregistrer. L'authentification unique, RustDesk et les
Notifications apparaissent après le premier enregistrement. Un avertissement indique que
l'hôte, le port NATS, l'organisation, le pays et le domaine DNS des ordinateurs ne peuvent plus
changer dès qu'un ordinateur est enrôlé. Choisissez-les donc avec soin.

En ligne de commande, envoyez au minimum `host`, `admin_password`, `org_name` et
`org_country` :

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Les appels suivants n'envoient que les champs à modifier. Une requête sans `host` conserve
celui qui est enregistré.

Let's Encrypt exige pour `host` un nom de domaine public valide, qui pointe vers le nœud. Ne
mettez `lets_encrypt` à `true` que dans ce cas, sinon la demande de certificat échoue. Sans
cela, Traefik sert un certificat auto-signé. L'enrôlement n'en dépend pas : il a son propre
port et son propre certificat, voir [Enrôler des agents](#enrôler-des-agents).

Le mot de passe administrateur est celui du compte local `openuem` de la console. Il doit
compter 12 à 64 caractères, avec une lettre majuscule, une lettre minuscule, un chiffre et un
des caractères `. , _ + : @ % ^ = ~ -`. Aucun autre symbole n'est autorisé. Vide, le mot de
passe actuel est conservé.

### Champs écrits dans les certificats

Le premier enregistrement crée la CA OpenUEM et les certificats de tous les services et des
agents. Ces champs y sont écrits :

| Champ | Valeur par défaut | Utilisation |
|---|---|---|
| `host` | aucune | console, nom du serveur NATS, URL OCSP `http://<host>/ocsp` |
| `nats_port` | 4433, ou le port libre suivant | port public où les agents se connectent |
| `org_name` | `OpenUEM` | organisation des certificats |
| `org_country` | aucune | deux lettres majuscules, par exemple `FR` |
| `org_province`, `org_locality`, `org_address` | vide | reste du sujet du certificat |
| `agents_domain` | l'hôte sans son premier label | nom de chaque ordinateur pour l'assistance à distance |

Les champs de l'organisation refusent `, " ' \ = + < > ; #` : ils vont dans la liste
d'autorisation de NATS.

Choisissez-les avant le premier agent. Tant que des agents sont enrôlés, le module refuse de
les modifier, car tous les agents perdraient la connexion. La page Paramètres les affiche alors
verrouillés. Avant le premier agent, un changement recrée tous les certificats.

Le port NATS doit être hors de la plage de l'allocateur de ports NS8, de 20000 à 45000, et ne
pas être utilisé par un autre module ou processus du nœud. Le module l'ouvre dans le pare-feu.

### Pare-feu

Les ordinateurs atteignent deux ports TCP du nœud : le port NATS et le port d'enrôlement. Le
module ouvre les deux dans le pare-feu. Le port d'enrôlement est choisi par le module, à partir
de 4434, et n'apparaît pas dans les Paramètres. Lisez-le dans l'environnement de l'instance, ou
dans le `--port` d'une commande d'installation :

```sh
runagent -m openuem1 env | grep ENROLL_PORT
```

Un réseau qui ne laisse sortir que le port 443 bloque l'enrôlement. Ouvrez le port
d'enrôlement vers le nœud.

### Authentification unique

Choisissez un domaine utilisateur NS8 et un groupe d'accès dans les Paramètres. Seuls les
membres de ce groupe peuvent se connecter, et chacun d'eux obtient le contrôle total de tous
les ordinateurs. Le groupe est obligatoire : sans lui, tous les utilisateurs du domaine
auraient ce contrôle.

```sh
api-cli run module/openuem1/configure-module --data '{"user_domain": "example.org", "access_group": "uem-admins"}'
```

La console affiche alors un bouton d'authentification unique à côté de la connexion locale.
Celle-ci passe par Dex à l'adresse `https://<host>/dex`, qui vérifie l'utilisateur et le groupe
dans le domaine utilisateur. Un compte est créé dans OpenUEM à la première connexion.

Le compte local `openuem` continue de fonctionner. Si le domaine utilisateur est supprimé,
l'authentification unique se désactive et seul le compte local reste. Envoyez un `user_domain`
vide pour la désactiver.

### Email

OpenUEM envoie ses notifications par le smarthost du cluster. Le module copie les réglages du
smarthost dans OpenUEM à chaque enregistrement et à chaque changement du smarthost. Sans
smarthost, aucun email ne part et les Paramètres affichent un avertissement.

L'expéditeur est `noreply@<host>`, sauf si `mail_from` est défini.

## Enrôler des agents

Ouvrez la page **Agents** et cliquez sur **Ajouter un ordinateur**. Indiquez le nom d'hôte de
l'ordinateur et une description facultative. Le module affiche les commandes d'installation une
seule fois. Elles contiennent un token qui fonctionne une fois et expire après 24 heures.

Lors de l'enrôlement, le module signe un nouveau certificat pour cet ordinateur uniquement. Le
token est alors consommé. Ne conservez pas les commandes dans un script, un ticket ou une
messagerie instantanée : la première personne qui les exécute obtient le certificat.

La page relie un ordinateur à son agent par le nom d'hôte. Utilisez le nom que l'ordinateur
transmet, court ou complet : seul le premier label est comparé.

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

Lancez la commande dans un shell en tant que root. Le script installe le paquet
`openuem-agent` deb ou rpm, avec EPEL sur Enterprise Linux. Il écrit les certificats dans
`/etc/openuem-agent/certificates`, définit le serveur NATS, le port 1443 du proxy VNC et le
port SFTP 2022, et ouvre ces deux ports dans firewalld ou ufw.

### Windows

Lancez la commande dans PowerShell en tant qu'administrateur. Le script télécharge
l'installateur de l'agent et le lance avec les certificats et les mêmes ports.

### Port et certificat d'enrôlement

L'enrôlement ne passe pas par Traefik. Les ordinateurs l'atteignent en TLS sur le port
d'enrôlement, voir [Pare-feu](#pare-feu). Son certificat est signé par la CA OpenUEM pour
l'hôte. Le module en émet un nouveau quand l'hôte change et après une restauration ou un
clonage. Le certificat dure 825 jours. Une vérification quotidienne le renouvelle quand il
reste moins de 60 jours, puis redémarre le service d'enrôlement. Chaque démarrage du service
effectue la même vérification. Pour le renouveler immédiatement, exécutez :

```sh
runagent -m openuem1 systemctl --user restart openuem-enroll
```

La commande contient l'empreinte SHA-256 de la CA OpenUEM. Le script télécharge la CA depuis le
port d'enrôlement, vérifie l'empreinte, puis ne fait confiance qu'à cette CA. Let's Encrypt, un
redémarrage ou une réinstallation de Traefik ne changent rien : les commandes continuent de
fonctionner jusqu'à l'expiration du token.

Le script s'arrête avant d'installer quoi que ce soit dans les cas suivants :

- la CA ne correspond pas à la commande : « the CA of host:port does not match the install
  command ». La commande a été faite par une autre instance, ou les certificats ont été
  recréés ;
- le certificat du serveur n'est pas valide pour l'hôte ou n'est pas signé par la CA :
  « the certificate of host:port is not valid for host or not signed by the OpenUEM CA ». Le
  nom d'hôte de la commande mène à un autre serveur ;
- le port ne répond pas : « port N of host is not reachable, check the firewall ».

Les commandes affichées avant la mise à jour qui a donné à l'enrôlement son propre port ne
fonctionnent plus : elles reçoivent « the token was refused ». Créez de nouvelles commandes
avec **Nouvelles commandes d'installation** dans le menu de l'ordinateur.

### Gérer les ordinateurs

Chaque ordinateur a un état. **En attente d'installation** signifie que le token n'est pas
encore utilisé. **Enrôlé** signifie que l'ordinateur a son certificat. **Token expiré**
signifie que le token n'a pas été utilisé à temps. **Révoqué** signifie que le certificat ne
fonctionne plus.

Le menu d'un ordinateur propose trois actions :

- **Nouvelles commandes d'installation** crée un nouveau token. Utilisez cette action quand le
  token a expiré, que les commandes ont été perdues, ou que l'ordinateur a été réinstallé. Le
  certificat actuel reste valide jusqu'à ce que l'ordinateur s'enrôle avec le nouveau token,
  puis il est révoqué.
- **Révoquer** révoque le certificat immédiatement. Le module redémarre NATS : l'agent de cet
  ordinateur est donc coupé et tous les autres agents se reconnectent en quelques secondes.
- **Supprimer** révoque le certificat et retire l'ordinateur de la liste. L'agent reste dans la
  console OpenUEM : supprimez-le là aussi.

### Agents enrôlés avec le certificat partagé

Les anciennes versions du module donnaient le même certificat à tous les agents. Ces agents
continuent de fonctionner. La page Agents les signale comme des agents sans ordinateur. Pour
donner à l'un d'eux son propre certificat, ajoutez un ordinateur avec le même nom d'hôte et
lancez ses commandes sur celui-ci. Le script remplace le certificat et redémarre l'agent.

### Admettre l'agent

Chaque nouvel agent apparaît dans la console, page Agents. Ouvrez son menu `...` et cliquez sur
Admettre. L'admission envoie à l'agent le certificat qui chiffre VNC. Sans lui, l'assistance à
distance reste désactivée. L'agent envoie son rapport toutes les 60 minutes : redémarrez-le
pour voir le changement immédiatement.

## Sauvegarde, restauration et clonage

La sauvegarde du module contient les secrets, les certificats, la clé RustDesk et un export de
la base de données OpenUEM. L'export est fait à chaque sauvegarde puis supprimé après
celle-ci. Le module doit fonctionner pendant la sauvegarde, sinon la sauvegarde échoue.

La liste des ordinateurs est dans la sauvegarde, avec le numéro de série de chaque certificat.
Les tokens d'enrôlement ne sont pas dans la sauvegarde et ne sont pas clonés. Une instance
restaurée ou clonée n'accepte jamais un token de la source : créez de nouvelles commandes pour
les ordinateurs encore en attente d'installation. Le port d'enrôlement est choisi à nouveau sur
le nœud cible et peut changer, ce qui ne casse rien puisque les anciennes commandes ne sont de
toute façon plus valables.

Une restauration ou un clonage est une copie complète : même hôte, mêmes certificats, même base
de données. La copie liste les ordinateurs de la source, et sa base de données contient les
mêmes agents.

### Restauration

Utilisez une restauration après une panne, avec le même hôte. Une restauration rétablit les
certificats et la base de données. Les agents se reconnectent dès que le nom d'hôte mène au
nouveau nœud et que le port NATS y est ouvert. Le port NATS reste le même.

Si une autre instance du même nœud occupe ce port NATS, l'instance restaurée ne démarre pas.
Supprimez l'autre instance, puis enregistrez les Paramètres de l'instance restaurée.

### Clonage

Utilisez un clonage pour déplacer l'instance vers un autre nœud, avec le même hôte. Le clone
démarre immédiatement sur le nœud cible. Supprimez la source et faites pointer le nom d'hôte
vers le nœud cible : les agents suivent, puisque les certificats et le port NATS sont les
mêmes. Créez à nouveau les commandes d'installation sur le clone, pour les ordinateurs encore
en attente d'installation.

Sur le même nœud, la source occupe le port NATS et le clone reste arrêté. Supprimez la source,
puis enregistrez les Paramètres du clone pour le démarrer.

### Une copie avec un autre hôte

L'hôte, l'organisation, le port NATS et le domaine des ordinateurs sont verrouillés tant que la
base de données de la copie contient des agents enrôlés. Les agents de la source comptent. Une
instance restaurée ou clonée refuse donc un nouvel hôte avec la même erreur que la source.

Le verrou ne s'applique pas à un clone sur le même nœud tant que la source fonctionne encore :
le clone n'a pas de route et l'hôte mène à la source. Enregistrez les Paramètres de ce clone
avec un nouvel hôte et un port NATS libre. Sur un autre nœud, et après une restauration, le
verrou s'applique. La suppression ou la révocation d'un ordinateur ne le lève pas : ces actions
modifient la liste des ordinateurs de NS8 et la liste de révocation, pas les agents de la base
de données. Aucune action du module ne vide cette table. Pour exécuter une instance séparée
avec un autre hôte, installez plutôt une nouvelle instance.

Un nouvel hôte, ou tout autre champ verrouillé, crée une nouvelle CA sur la copie, et de
nouveaux certificats. Les agents de la source ne font pas confiance à cette CA et restent avec
la source. Un ordinateur enrôlé sur la copie avant le changement doit être enrôlé à nouveau
avec de nouvelles commandes d'installation.

Une restauration, un clonage et un déplacement désactivent Let's Encrypt, parce que le DNS peut
encore pointer vers l'ancien nœud. Réactivez-le dans les Paramètres quand le nom d'hôte pointe
vers le nouveau.

## Mise à jour

Une mise à jour redémarre tous les conteneurs et applique à nouveau les paramètres, au cas où
la console aurait modifié son schéma de base de données.

La première mise à jour avec le port d'enrôlement choisit ce port, l'ouvre dans le pare-feu et
y démarre le serveur d'enrôlement, sans nouvel enregistrement des Paramètres. Les agents
enrôlés continuent de fonctionner.

## Désinstallation

```sh
remove-module --no-preserve openuem1
```

Le module ferme les ports NATS, d'enrôlement et RustDesk et libère le domaine utilisateur. Les
agents restent installés sur les ordinateurs et essaient de se reconnecter. Désinstallez-les
des ordinateurs à la main.

## Dépannage

L'agent envoie son rapport toutes les 60 minutes. Redémarrez-le pour forcer un rapport après un
changement.

### Sur le nœud NS8

Listez les agents et ce qu'ils ont transmis :

```sh
runagent -m openuem1 podman exec postgres-app psql -U openuem -d openuem -Atc \
    "select hostname, agent_status, certificate_ready, vnc, vnc_proxy_port, sftp_port, ip from agents"
```

`certificate_ready` reste à `f` tant que l'agent n'a pas été admis et n'a pas envoyé un nouveau
rapport.

Vérifiez les services et la configuration :

```sh
runagent -m openuem1 systemctl --user list-units --all "*.service"
api-cli run module/openuem1/get-configuration
```

Lisez les journaux de l'instance :

```sh
journalctl _UID=$(id -u openuem1) --since -1h | grep -iE "error|cert"
```

Vérifiez le port d'enrôlement depuis un ordinateur. Téléchargez la CA, puis envoyez un faux
token avec cette CA comme seule autorité de confiance. La réponse doit être 404 :

```sh
curl -sk -o ca.cer https://<host>:<port>/ca.cer
curl -s --cacert ca.cer -o /dev/null -w "%{http_code}\n" https://<host>:<port>/AAAAAAAAAAAAAAAAAAAAAAAA
```

`000` avec une erreur de certificat signifie que le nom d'hôte ne correspond pas au certificat.
Un délai dépassé signifie que le port est fermé entre l'ordinateur et le nœud.

Vérifiez que la console atteint le port SFTP d'un agent :

```sh
runagent -m openuem1 podman exec postgres-app bash -c "timeout 5 bash -c '</dev/tcp/<agent ip>/2022' && echo ok"
```

### Sur un ordinateur Linux

```sh
systemctl status openuem-agent openuem-agent-updater
journalctl -u openuem-agent --since -1h
ls /etc/openuem-agent/certificates
grep -E "NATSServers|VNCProxyPort|SFTPPort" /etc/openuem-agent/openuem.ini
ss -ltnp | grep openuem-agent
firewall-cmd --list-ports
systemctl restart openuem-agent
```

`server.cer` et `server.key` apparaissent dans `certificates/` après l'admission.
Le proxy VNC n'écoute sur 1443 que pendant qu'une session est ouverte. SFTP écoute en
permanence sur 2022.

Si l'agent échoue avec `status=216/GROUP`, le groupe est absent. Le RPM ne le crée pas :

```sh
groupadd -r openuem-agent
chgrp -R openuem-agent /etc/openuem-agent
systemctl restart openuem-agent openuem-agent-updater
```

### Sur un ordinateur Windows

Lancez PowerShell en tant qu'administrateur. Sans cela, le dossier des certificats et le
service renvoient un accès refusé.

```powershell
Get-Service *openuem*
Get-ChildItem 'C:\Program Files\OpenUEM Agent\certificates' | Select-Object Name
Restart-Service openuem-agent
```

Si l'enrôlement échoue avec « the underlying connection was closed », la commande télécharge un
ancien `enroll.ps1`. Mettez à jour l'instance et affichez à nouveau les commandes.

Les problèmes d'assistance à distance sont traités dans son
[guide](remote-assistance.md#dépannage).
