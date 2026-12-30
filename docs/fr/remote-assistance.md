# Assistance à distance

[English](../remote-assistance.md) · **Français** · [Español](../es/remote-assistance.md) · [Italiano](../it/remote-assistance.md) · [Deutsch](../de/remote-assistance.md)

OpenUEM propose deux façons d'ouvrir l'écran d'un ordinateur. RustDesk est la plus simple avec
ce module : aucun certificat à importer, aucun nom DNS par ordinateur et aucun port entrant sur
les ordinateurs. VNC a besoin des trois.

## RustDesk

Le module peut exécuter un serveur d'ID et de relais RustDesk. Activez Serveur RustDesk dans
les Paramètres, dans sa propre section, et enregistrez. Le module écrit l'adresse du serveur et
sa clé dans les réglages RustDesk globaux de la console. L'administrateur ne saisit rien dans
la console.

```mermaid
flowchart LR
    A["Admin computer<br/>RustDesk client"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    C["Computer<br/>RustDesk client<br/>openuem-agent"] -- "TCP P-1, P, P+1<br/>UDP P" --> S
    subgraph NS8
        S["rustdesk-app<br/>hbbs and hbbr"]
    end
```

Le serveur utilise un bloc de ports fixes autour d'un port de base P, 11116 par défaut. hbbs
écoute sur P-1, P et P+2 en TCP et sur P en UDP. hbbr écoute sur P+1 et P+3. Le nœud les ouvre
tous dans le pare-feu. P+2 et P+3 sont les ports WebSocket, inutilisés pour l'instant.

Le bloc reste sous 20000, hors de la plage de l'allocateur de ports NS8. La première fois, le
module prend le premier bloc libre à partir de 11116, par pas de 5. L'enregistrement est refusé
quand un port du bloc est utilisé sur le nœud, par exemple par une autre instance OpenUEM ou
par ns8-rustdesk, et l'erreur propose le bloc libre suivant. Le port de base peut changer à
tout moment : la console envoie l'adresse du serveur à l'ordinateur à chaque session.

Installez le client RustDesk :

- sur chaque ordinateur. Quand RustDesk est activé, les commandes d'enrôlement de la page
  Agents l'installent avec l'agent (`--rustdesk` pour Linux, `-RustDesk` pour Windows). L'agent
  configure RustDesk mais ne l'installe pas.
- une fois sur l'ordinateur de l'administrateur, depuis <https://rustdesk.com/download>. Le
  lien de la console lui donne le serveur et la clé. Vous pouvez aussi saisir le serveur ID, le
  serveur relais et la clé affichés sur la page Agents, sous Paramètres, Réseau, Serveur
  ID/relais du client.

Les ordinateurs et l'ordinateur de l'administrateur doivent atteindre les ports TCP et UDP du
bloc. Un réseau qui ne laisse sortir que 80 et 443 bloque RustDesk.

La console 0.12.0 place la clé dans le lien `rustdesk://` sans l'échapper, et le client lit un
`+` comme une espace ([open-uem/openuem-console#508](https://github.com/open-uem/openuem-console/issues/508)).
Le module crée une clé sans `+` pour l'éviter. La clé est dans la sauvegarde.

La désactivation de RustDesk arrête le serveur, ferme les ports et supprime les réglages
RustDesk globaux écrits par le module. Un réglage RustDesk enregistré pour un tenant dans la
console est prioritaire sur le réglage global.

## VNC

Le navigateur de l'administrateur se connecte directement à l'agent par VNC. NS8 n'est pas sur
le chemin.

```mermaid
flowchart LR
    B[Admin browser] -- "https://host/<br/>console" --> NS8["NS8<br/>OpenUEM console"]
    B -- "wss://computer.domain:1443/ws<br/>certificate of the OpenUEM CA" --> P
    NS8 -- "SFTP :2022" --> P
    subgraph PC[Computer]
        P["openuem-agent<br/>VNC proxy"] --> V["VNC server<br/>x11vnc, TightVNC"]
    end
```

Quatre conditions doivent être réunies :

1. L'agent est admis dans la console. Il a donc le certificat qui chiffre VNC.
2. Un serveur VNC est installé sur l'ordinateur.
3. `<computer>.<DNS domain>` est résolu depuis l'ordinateur de l'administrateur, et le port
   1443 de l'ordinateur est ouvert.
4. Le navigateur de l'administrateur fait confiance à la CA OpenUEM.

## Domaine DNS des ordinateurs

La console ouvre `<computer>.<DNS domain>`. Le domaine DNS est un paramètre du module, dans les
Paramètres, dans la section Valeurs des certificats. Vide, il s'agit de l'hôte de la console
sans son premier label : `uem.example.org` donne `example.org`.

Le nom est aussi écrit dans le certificat de l'agent à l'admission. Après un changement,
régénérez les certificats des agents admis dans la console. Le module refuse le changement
tant que des agents sont enrôlés.

Un ordinateur Linux peut transmettre son nom complet, par exemple `PC1.EXAMPLE.ORG`. La console
ajoute alors à nouveau le domaine DNS et ouvre `pc1.example.org.example.org`. Donnez à
l'ordinateur un nom d'hôte court, ou ajoutez ce nom au DNS.

Un enregistrement DNS générique, comme `*.example.org`, répond pour tous les ordinateurs avec
la même adresse. Ajoutez un enregistrement par ordinateur, ou une ligne `/etc/hosts` sur
l'ordinateur de l'administrateur.

## Serveur VNC

### Linux

Le paquet de l'agent installe x11vnc. Une session graphique doit être ouverte sur
l'ordinateur.

### Windows

L'agent fonctionne avec TightVNC, UltraVNC ou TigerVNC winvnc. OpenUEM recommande TightVNC,
le serveur seulement, pas en tant que service :

```powershell
$msi = "$env:TEMP\tightvnc.msi"
Invoke-WebRequest -UseBasicParsing -OutFile $msi 'https://www.tightvnc.com/download/2.8.85/tightvnc-2.8.85-gpl-setup-64bit.msi'
$p = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /quiet /norestart ADDLOCAL=Server SERVER_REGISTER_AS_SERVICE=0"
"msiexec exit code: $($p.ExitCode)"
Restart-Service openuem-agent
```

`msiexec` avec `/quiet` n'affiche rien, même quand le fichier est absent : vérifiez le code de
sortie, 0 signifie installé. L'agent transmet le serveur VNC à son prochain rapport, d'où le
redémarrage.

## Faire confiance à la CA OpenUEM

Le navigateur ouvre le proxy VNC par un websocket. Un websocket n'affiche aucun avertissement
de certificat : quand le navigateur ne fait pas confiance au certificat de l'ordinateur, il
coupe la connexion sans un mot.

La méthode rapide : ouvrez une fois `https://<computer>.<DNS domain>:1443/` et acceptez le
certificat. Le navigateur réutilise cette exception pour le websocket. Elle est perdue au
redémarrage du navigateur, et il en faut une par ordinateur.

La méthode durable : importez la CA OpenUEM une fois. Elle est sur la page Agents, et à
l'adresse `https://<host>/enroll/ca.cer`.

Sous Linux, Chrome lit le magasin de CA de l'utilisateur de NSS (`certutil` est dans
`nss-tools` ou `libnss3-tools`) :

```sh
curl -sk -o /tmp/openuem-ca.cer https://<host>/enroll/ca.cer
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "OpenUEM CA <host>" -i /tmp/openuem-ca.cer
```

Firefox a son propre magasin : Paramètres, Vie privée et sécurité, Certificats, Autorités,
Importer, puis cochez "Trust this CA to identify websites" (faire confiance à cette CA pour
identifier des sites web).

Sous Windows, après avoir téléchargé le fichier depuis la page Agents :

```powershell
Import-Certificate -FilePath .\ca.cer -CertStoreLocation Cert:\CurrentUser\Root
```

Redémarrez le navigateur après l'importation.

## Connexion

Chaque clic sur Connecter crée un nouveau code PIN sur l'ordinateur. Saisissez le code PIN
affiché après le dernier clic.

## Dépannage

Ouvrez `https://<computer>.<DNS domain>:1443/` dans le navigateur qui ouvre la console,
pendant qu'une session est ouverte. Le proxy VNC n'écoute qu'à ce moment.

- Une page avec `{"message":"Not Found"}` et sans avertissement de certificat : le nom est
  résolu et la CA est approuvée.
- Un avertissement de certificat : la CA n'est pas importée. Acceptez le certificat à cet
  endroit pour cette session, ou importez la CA.
- Une erreur de nom ou de connexion : le DNS ou le pare-feu.

Depuis un ordinateur d'administrateur sous Windows, vérifiez le port pendant une session :

```powershell
Test-NetConnection <agent hostname> -Port 1443
```

Si VNC échoue avec « Wrong authentication or server could not be reached » même avec un code
PIN récent, un `tvnserver` d'une session précédente tourne peut-être encore avec l'ancien mot
de passe. L'agent ne l'arrête pas toujours. Vérifiez l'heure de démarrage, arrêtez-le, puis
cliquez à nouveau sur Connecter :

```powershell
Get-Process tvnserver | Select-Object Id, StartTime
Stop-Process -Name tvnserver -Force
```

Sur le nœud NS8, `vnc` et `vnc_proxy_port` de la table des agents montrent ce que chaque agent
a transmis. Voir le [guide de l'administrateur](admin-guide.md#sur-le-nœud-ns8).
