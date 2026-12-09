# Guide de lancement et bilan — Labs 2 à 6

Ce bilan décrit les modifications apportées au dépôt de l’équipe. Il indique également les éléments déjà présents et les vérifications qui restent à effectuer.


## 1. Cloner et vérifier les prérequis

Exécuter les blocs de commandes dans PowerShell, dans l’ordre indiqué. Installer Git et Docker Desktop au préalable, puis démarrer Docker Desktop avant de lancer la pile. Aucun dossier LABS préalable n’est nécessaire. Git crée le dossier du projet dans Téléchargements.

```powershell
Set-Location "$env:USERPROFILE\Downloads"
git clone https://github.com/ayamoujoud/msoa-ecommerce-backend.git
Set-Location .\msoa-ecommerce-backend
git switch main
git status --short --branch
git log -3 --oneline
docker compose version
docker info --format '{{.ServerVersion}}'
```

Le dépôt GitHub est public, donc le clonage est possible sans connexion. Si le projet a déjà été cloné ailleurs, ouvrir ce dossier dans PowerShell et reprendre à git switch main. Si le dossier existe déjà dans Téléchargements, passer directement à `Set-Location .\msoa-ecommerce-backend`. Vérifier que `git log` affiche le commit d’intégration `255e3b9`. Tant que ce commit n’est pas publié sur GitHub, utiliser le clone local préparé qui le contient. Sur une installation Docker fonctionnelle, la dernière commande affiche la version du moteur.

## 2. Construire et démarrer la pile

```powershell
$compose = @('-f', 'compose.yaml', '-f', 'compose.local.yaml')
docker compose @compose config --quiet
docker compose @compose up -d --build --wait
docker compose @compose ps -a
docker compose @compose logs --tail 50 inventory-service api-gateway
```

La validation réussit sans message. Après le démarrage, les services de la pile devraient être en cours d’exécution, MySQL, Kafka et RabbitMQ devraient apparaître en bonne santé et `kafka-init` devrait se terminer avec le code 0. Les journaux d’Inventory devraient indiquer qu’Uvicorn écoute sur le port 8083. En cas d’erreur de connexion au moteur Docker, vérifier que Docker Desktop fonctionne en mode conteneurs Linux.

## 3. Vérifier les réponses attendues

Une fois la pile démarrée, ouvrir Swagger UI dans le navigateur par défaut depuis PowerShell.

```powershell
Start-Process 'http://localhost:8080/docs'
```

La page doit afficher le titre **E-commerce API Gateway** et la liste des opérations de l’API.

```powershell
$base = 'http://localhost:8080'
Invoke-RestMethod "$base/registry/services"
Invoke-RestMethod "$base/inventory"
Invoke-RestMethod "$base/catalog/products"
Invoke-RestMethod -Method Post "$base/inventory/api/inventory/check" `
  -ContentType 'application/json' `
  -Body '{"items":[{"productId":2147483647,"quantity":1}]}'
```

- Le registre devrait afficher les adresses internes d’Auth, Catalog, Inventory, Orders, Payments et Shipping.
- Inventory devrait répondre par `{"message":"Inventory Service is running!"}`.
- Le catalogue devrait retourner une liste JSON de produits. La liste dépend des données présentes.
- Pour cet identifiant absent d’une base neuve, la vérification du stock devrait répondre par `{"available":false}`.

Pour arrêter la pile tout en conservant les volumes, exécuter `docker compose @compose down`.

## 4. Publier les commits GitHub sur main

### Examiner les modifications avant de publier

Ouvrir PowerShell dans le dossier `msoa-ecommerce-backend` qui contient les modifications locales. Les commandes suivantes actualisent la référence distante et affichent les changements, sans les publier.

```powershell
git switch main
git fetch origin
git remote get-url origin
git status --short --branch
git log --oneline origin/main..main
git diff --stat origin/main...main
git diff --check origin/main...main
git diff origin/main...main -- inventory-service compose.yaml compose.local.yaml
git merge-base --is-ancestor origin/main main
$LASTEXITCODE
```

Le dépôt distant attendu est `https://github.com/ayamoujoud/msoa-ecommerce-backend.git`. La liste des commits doit contenir `255e3b9` (intégration d’Inventory) et les mises à jour du guide. `git diff --check` doit se terminer sans message. La dernière commande doit afficher `0`. Si elle affiche `1`, `main` sur GitHub contient des commits absents de la branche locale. Intégrer ces commits avant de publier. Les modifications des Labs 2 à 6 sont détaillées ci-dessous.

### Vérifier le compte de Hajar

```powershell
gh auth login --hostname github.com --git-protocol https --web
gh auth switch --hostname github.com --user Hajar875
gh api user --jq .login
gh repo view ayamoujoud/msoa-ecommerce-backend --json viewerPermission --jq .viewerPermission
```

L’identité affichée doit être `Hajar875` et le droit doit être `WRITE`, `MAINTAIN` ou `ADMIN`. Exécuter le bloc suivant seulement après ces vérifications et la revue des changements.

### Publier puis confirmer

```powershell
git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push origin main
git rev-parse HEAD
git ls-remote origin refs/heads/main
```

Après publication, la révision locale et celle de `refs/heads/main` doivent correspondre. Si GitHub exige une pull request ou indique que `main` a avancé, respecter cette règle ou intégrer les nouveaux commits avant de réessayer.

## Lab 2 — Développement des microservices

- Intégration du microservice Inventory depuis la branche `origin/inventory-service`, au commit `0069091`, dans le répertoire `inventory-service/` du dépôt commun.
- Conservation de l’application FastAPI, du modèle de stock et des opérations REST existantes. Le code de l’interface React et les fichiers locaux de configuration, de données et de cache sont restés sur leur branche d’origine.
- MySQL reste le moteur de déploiement. La variable `DATABASE_URL` permet d’utiliser une base SQLite temporaire pour les essais.
- Le fonctionnement complet du parcours d’achat dans React n’a pas été vérifié.

## Lab 3 — Contrats d’API REST

- Les routes Inventory importées couvrent la consultation du stock par produit, la vérification de disponibilité, la réservation et la libération du stock. Les URL et les formats de requête existants ont été conservés.
- Aucun contrat REST n’a été réécrit. Le dépôt contenait déjà le contrat du catalogue dans `catalog-service/API_CONTRACT.md`.
- Un essai local a confirmé que la lecture REST du stock reflète les réservations et libérations effectuées par gRPC. La conformité de toutes les API aux contrats du Lab 3 reste à vérifier.

## Lab 4 — Communication entre microservices

- Conservation de l’appel gRPC `CheckStock` de la branche Inventory. Ajout de `Check`, `Reserve` et `Release` pour satisfaire le contrat déjà utilisé par Orders.
- Les appels gRPC réutilisent la logique de stock des routes REST. Le serveur gRPC démarre et s’arrête avec l’application Inventory.
- Les essais locaux ont couvert la disponibilité, la réservation, le refus pour stock insuffisant et la libération. Les flux Kafka et RabbitMQ étaient déjà présents dans le dépôt. Le test local a confirmé la consommation par Analytics d’un événement de consultation publié dans Kafka et la création d’une expédition après un paiement simulé via RabbitMQ.

## Lab 5 — Passerelle et découverte de services

- La passerelle et le registre de services étaient déjà intégrés à `main`, notamment par les commits `31ffb82` et `2647e29`. Le sujet du Lab 5 n’était pas dans le dossier fourni.
- Au démarrage sous Compose, la passerelle initialise son registre avec les adresses internes des six microservices, dont Inventory. Les opérations existantes d’enregistrement, de consultation et de suppression restent disponibles.
- La configuration Compose a été validée. Le registre a affiché les six microservices et une requête via la passerelle vers chacun a renvoyé HTTP 200.

## Lab 6 — Conteneurisation et déploiement

- Ajout d’un Dockerfile pour Inventory sur `python:3.13-slim`, avec installation des dépendances avant la copie du code pour réutiliser le cache de construction. Le fichier `.dockerignore` exclut les paramètres locaux et les caches. Le conteneur utilise les ports 8083 pour HTTP et 50051 pour gRPC. `EXPOSE` les documente. Leur publication sur l’hôte dépend de la configuration réseau.
- Ajout d’un Dockerfile pour Analytics et configuration de son accès à Kafka par le nom de service Compose.
- Correction de `compose.yaml`. Ajout de MySQL pour Inventory, connexion d’Orders à Inventory par gRPC, attente de la disponibilité de RabbitMQ et correction des chemins de persistance de Payments et Shipping. Les données de MySQL, Kafka, RabbitMQ et des services avec base locale utilisent des volumes nommés.
- La passerelle conserve le port hôte 8080 par défaut. Shipping et l’interface de gestion de RabbitMQ sont accessibles localement sur l’interface de bouclage. Les services communiquent entre eux à l’aide des noms DNS de Compose.
- Une machine virtuelle par service embarque son propre système d’exploitation. Les conteneurs partagent le noyau de l’hôte, ce qui réduit le coût en ressources et le temps de démarrage. Inventory utilise des fichiers Python et des stubs gRPC déjà générés, sans étape de compilation de l’application.

### Vérifications effectuées

Les deux configurations Compose ont passé la validation. Les essais REST et gRPC d’Inventory ont réussi avec une base SQLite temporaire. Les huit images applicatives ont été construites localement. MySQL, Kafka et RabbitMQ ont démarré avec un état sain. Le test de commande a utilisé un stock de démonstration dans MySQL, puis a confirmé la réservation gRPC, le paiement simulé et la création de l’expédition. Une base Inventory neuve doit être alimentée avant de reproduire ce test.
### Publication et déploiement depuis un registre

Publier les quatre images ci-dessous sous des noms accessibles à l’équipe, puis renseigner les variables dans le fichier `.env` de la machine de déploiement.

| Variable | Image locale |
| --- | --- |
| `INVENTORY_IMAGE` | `msoa-lab6/inventory-service:1.0` |
| `ANALYTICS_IMAGE` | `msoa-lab6/analytics-service:1.0` |
| `GATEWAY_IMAGE` | `msoa-lab6/api-gateway:1.1` |
| `SHIPPING_IMAGE` | `msoa-lab6/shipping-service:1.1` |

Exemple pour Inventory, après connexion à Docker Hub et remplacement de `COMPTE_DOCKERHUB` par le compte de publication.

```powershell
docker tag msoa-lab6/inventory-service:1.0 COMPTE_DOCKERHUB/inventory-service:1.0
docker push COMPTE_DOCKERHUB/inventory-service:1.0
docker pull COMPTE_DOCKERHUB/inventory-service:1.0
```

Après publication, un membre de l’équipe peut vérifier l’accès avec `docker pull`. Configurer les mots de passe MySQL et RabbitMQ ainsi que le secret JWT dans l’environnement de déploiement. La commande `docker compose up -d --pull missing` permet ensuite de démarrer à partir des images publiées. Les nouvelles images n’ont pas encore été publiées.
