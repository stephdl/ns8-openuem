# ns8-openuem

[English](README.md) · **Français** · [Español](README.es.md) · [Italiano](README.it.md) · [Deutsch](README.de.md)

La gestion des postes avec [OpenUEM](https://openuem.eu) pour
[NethServer 8](https://github.com/NethServer/ns8-core).
Inventaire, déploiement de logiciels, mises à jour et assistance à distance pour les
ordinateurs Windows et Linux. Le module ajoute ce qui manque à une installation OpenUEM
classique sur NS8 : l'enrôlement d'un agent en une ligne avec un token à usage unique et un
certificat pour chaque ordinateur, l'authentification unique avec un domaine utilisateur NS8,
les emails par le smarthost du cluster, et la sauvegarde, la restauration et le clonage avec
les outils de NS8.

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

La console d'administration passe par Traefik. Les agents se connectent directement à NATS sur
un port TCP public, 4433 par défaut, avec un certificat client. Les commandes d'installation
enrôlent un ordinateur sur un second port TCP public, 4434 par défaut, avec un TLS signé par
la CA OpenUEM : elles ne dépendent ni de Traefik ni de Let's Encrypt. L'assistance à distance
avec VNC va directement du navigateur de l'administrateur à l'ordinateur, sans jamais passer
par NS8. L'assistance à distance avec RustDesk passe par le serveur RustDesk que le module peut
exécuter, sur des ports fixes inférieurs à 20000.

## Documentation

- [Guide de l'administrateur](docs/fr/admin-guide.md) : installation, paramètres,
  authentification unique, enrôlement des agents, sauvegarde et restauration, dépannage.
- [Assistance à distance](docs/fr/remote-assistance.md) : le serveur RustDesk du module, ou VNC
  sur les ordinateurs avec le DNS et la CA que le navigateur de l'administrateur doit
  approuver.
- [Architecture](docs/fr/architecture.md) : réseau, conteneurs, certificats, enrôlement, actions.

## Démarrage rapide

```sh
add-module ghcr.io/stephdl/openuem:latest 1
```

La commande renvoie le nom de l'instance, par exemple `openuem1`. Remplissez ensuite la page
Paramètres, ou exécutez :

```sh
api-cli run module/openuem1/configure-module --data '{"host": "uem.example.org", "lets_encrypt": false, "admin_password": "Admin-pass-2026", "org_name": "Example", "org_country": "FR"}'
```

Let's Encrypt exige pour `host` un nom de domaine public valide, qui pointe vers le nœud. Ne
mettez `lets_encrypt` à `true` que dans ce cas, sinon la demande de certificat échoue.

Ouvrez la console à l'adresse `https://<host>/` et connectez-vous en tant que `openuem` avec
le mot de passe administrateur.

Choisissez l'hôte, le port NATS, l'organisation et le domaine DNS des ordinateurs avant le
premier agent. Ils sont écrits dans les certificats des agents. Le module refuse donc de les
modifier tant que des agents existent. Ouvrez ensuite la page Agents, ajoutez chaque
ordinateur et lancez-y ses commandes d'installation. Voir
[Enrôler des agents](docs/fr/admin-guide.md#enrôler-des-agents).

## Limites connues

- NATS donne les mêmes permissions à tous les certificats d'agent. Un certificat volé peut agir
  comme n'importe quel agent jusqu'à ce que vous le révoquiez. Des permissions par agent
  nécessitent une modification d'OpenUEM lui-même.
- Le module relie un ordinateur à son agent uniquement par le nom d'hôte. Un agent installé sur
  un autre ordinateur que celui déclaré apparaît comme un agent sans ordinateur.
- Les agents enrôlés avant les certificats par ordinateur gardent le certificat partagé. Ils
  apparaissent comme des agents sans ordinateur tant que vous ne les avez pas ajoutés et que
  vous n'avez pas relancé leurs commandes.
- La révocation d'un ordinateur redémarre NATS : tous les agents se reconnectent en quelques
  secondes.
- Il n'y a pas encore de script d'enrôlement pour macOS.
- La connexion à la console par certificat est désactivée. Le compte local `openuem` et
  l'authentification unique sont les seuls accès.
- Chaque membre du groupe d'accès obtient le contrôle total de tous les ordinateurs.
- L'assistance à distance exige que le navigateur de l'administrateur atteigne le port 1443 de
  l'ordinateur par son nom, et fasse confiance à la CA OpenUEM.
- L'agent envoie son rapport toutes les 60 minutes. Un changement sur un ordinateur apparaît à
  son prochain rapport.

## Tests

Les tests Robot Framework de [tests/](tests/) s'exécutent dans la CI sur un nœud NS8 vierge.
Ils installent le module, vérifient qu'une configuration sans hôte est refusée, le
configurent, vérifient que la console et la base de données répondent, enrôlent et révoquent un
ordinateur, puis suppriment le module.

Les tests unitaires de la bibliothèque Python sont dans [tests/unit/](tests/unit/). Ils
s'exécutent dans des conteneurs et ne nécessitent que podman : `tests/unit/run.sh` les lance
avec les versions de Python du core NS8, et la CI les exécute avant de construire les images.

## Traductions

L'interface est traduite en anglais, français, italien, allemand, espagnol, portugais,
portugais du Brésil et basque, dans `ui/public/i18n/<lang>/translation.json`. Ce README et les
pages de `docs/` sont traduits en français, espagnol, italien et allemand, dans
`README.<lang>.md` et `docs/<lang>/`.
