# Bilan des modifications — Labs 2 à 6

Ce bilan décrit les modifications apportées au dépôt de l’équipe. Il indique également les éléments déjà présents et les vérifications qui restent à effectuer.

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
- Les essais locaux ont couvert la disponibilité, la réservation, le refus pour stock insuffisant et la libération. Les flux Kafka et RabbitMQ étaient déjà présents dans le dépôt. Leur exécution de bout en bout reste à vérifier.

## Lab 5 — Passerelle et découverte de services

- La passerelle et le registre de services étaient déjà intégrés à `main`, notamment par les commits `31ffb82` et `2647e29`. Le sujet du Lab 5 n’était pas dans le dossier fourni.
- Au démarrage sous Compose, la passerelle initialise son registre avec les adresses internes des six microservices, dont Inventory. Les opérations existantes d’enregistrement, de consultation et de suppression restent disponibles.
- La configuration Compose a été validée. Le routage via la passerelle reste à vérifier avec la pile démarrée.

## Lab 6 — Conteneurisation et déploiement

- Ajout d’un Dockerfile pour Inventory sur `python:3.13-slim`, avec installation des dépendances avant la copie du code pour réutiliser le cache de construction. Le fichier `.dockerignore` exclut les paramètres locaux et les caches. Le conteneur utilise les ports 8083 pour HTTP et 50051 pour gRPC. `EXPOSE` les documente. Leur publication sur l’hôte dépend de la configuration réseau.
- Ajout d’un Dockerfile pour Analytics et configuration de son accès à Kafka par le nom de service Compose.
- Correction de `compose.yaml`. Ajout de MySQL pour Inventory, connexion d’Orders à Inventory par gRPC, attente de la disponibilité de RabbitMQ et correction des chemins de persistance de Payments et Shipping. Les données de MySQL, Kafka, RabbitMQ et des services avec base locale utilisent des volumes nommés.
- La passerelle conserve le port hôte 8080 par défaut. Shipping et l’interface de gestion de RabbitMQ sont accessibles localement sur l’interface de bouclage. Les services communiquent entre eux à l’aide des noms DNS de Compose.
- Une machine virtuelle par service embarque son propre système d’exploitation. Les conteneurs partagent le noyau de l’hôte, ce qui réduit le coût en ressources et le temps de démarrage. Inventory utilise des fichiers Python et des stubs gRPC déjà générés, sans étape de compilation de l’application.

### Validation et lancement local

```sh
docker build -t msoa-lab6/inventory-service:1.0 ./inventory-service
docker compose config --quiet
docker compose -f compose.yaml -f compose.local.yaml config --quiet
docker compose -f compose.yaml -f compose.local.yaml up -d --build
curl -f http://localhost:8080/registry/services
curl -f http://localhost:8080/inventory
```

Les deux configurations Compose ont passé la validation. Les essais REST et gRPC d’Inventory ont réussi avec une base SQLite temporaire. Le moteur Docker était arrêté lors de la vérification. Les constructions d’images, le test avec MySQL et les courtiers de messages ainsi que le déploiement complet restent à effectuer. Une base Inventory neuve est vide. Il faut charger du stock pour les identifiants du catalogue avant de tester la commande.

### Publication et déploiement depuis un registre

Publier les quatre images ci-dessous sous des noms accessibles à l’équipe, puis renseigner les variables dans le fichier `.env` de la machine de déploiement.

| Variable | Image locale |
| --- | --- |
| `INVENTORY_IMAGE` | `msoa-lab6/inventory-service:1.0` |
| `ANALYTICS_IMAGE` | `msoa-lab6/analytics-service:1.0` |
| `GATEWAY_IMAGE` | `msoa-lab6/api-gateway:1.1` |
| `SHIPPING_IMAGE` | `msoa-lab6/shipping-service:1.1` |

Exemple pour Inventory, après connexion à Docker Hub et remplacement de `COMPTE_DOCKERHUB` par le compte de publication.

```sh
docker tag msoa-lab6/inventory-service:1.0 COMPTE_DOCKERHUB/inventory-service:1.0
docker push COMPTE_DOCKERHUB/inventory-service:1.0
docker pull COMPTE_DOCKERHUB/inventory-service:1.0
```

Après publication, un membre de l’équipe peut vérifier l’accès avec `docker pull`. Configurer les mots de passe MySQL et RabbitMQ ainsi que le secret JWT dans l’environnement de déploiement. La commande `docker compose up -d --pull missing` permet ensuite de démarrer à partir des images publiées. Les nouvelles images n’ont pas encore été publiées.
