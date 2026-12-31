# Inventory Service · Lab 9

[Rapport Q1–12](LAB9-INVENTORY.md) · [Image Docker Hub](https://hub.docker.com/r/hajar21/inventory-service)

Service FastAPI de gestion des stocks. Les lectures, les mises à jour du disponible et les réservations utilisent PostgreSQL. Orders communique avec Inventory par gRPC avec authentification mutuelle. Cette branche modifie uniquement Inventory. Avant fusion, coordonner la configuration JWT et OAuth avec Auth et le certificat client gRPC avec Orders. Le Compose collectif ne fournit pas encore cette configuration. Utiliser le fichier Compose dédié pour les tests.

## Vérification rapide

Prérequis pour les tests complets — Docker Compose, Python 3, OpenSSL et PowerShell 7. Depuis la racine du dépôt, exécuter les commandes suivantes.

    docker pull hajar21/inventory-service:lab9
    docker run --rm --network none hajar21/inventory-service:lab9 python -m unittest app.test_security app.test_inventory_http
    pwsh -NoProfile -File lab9/verify.ps1

Pour tester les sources locales, remplacer le pull par `docker build -t hajar21/inventory-service:lab9 inventory-service`. Le script lance un projet Compose isolé, génère des certificats de test si nécessaire, insère un produit, vérifie les cinq routes et trois cas mTLS puis supprime sa base temporaire. Il signe des jetons de test avec une clé éphémère. Kafka est externe et la publication des événements reste hors de ce test.

## Lancement local

1. Exécuter `python lab9/certs.py` si le dossier .lab9-tls est absent. Les certificats expirent après 14 jours. Pour les renouveler, conserver l’ancien dossier hors du dépôt, régénérer la paire et redémarrer les deux services. Seul le dossier orders revient à Orders.
2. Définir DB_PASSWORD et AUTH_JWT_SECRET dans un fichier .env local ignoré par Git. Utiliser deux valeurs aléatoires distinctes de 32 caractères minimum. La clé JWT doit correspondre à celle du service Auth.
3. Exécuter `docker compose -f compose.inventory-lab9.yaml up -d --wait`. La documentation interactive est disponible sur http://127.0.0.1:8083/docs. Une base neuve est vide. Pour utiliser Kafka, définir KAFKA_BOOTSTRAP_SERVERS avec une adresse accessible au conteneur.

| Route sous /api/inventory | Scope | Effet |
|---|---|---|
| GET /{productId} | inventory:read | Lire le disponible |
| POST /check | inventory:read | Vérifier un panier |
| PUT /{productId} | inventory:write | Remplacer le disponible sans toucher aux réservations |
| POST /reserve et /release | inventory:reserve | Réserver ou compenser |

## Intégration avec le projet collectif

Le navigateur peut importer loginInventory depuis lab9/inventory.js sur la même origine que le gateway. Le JWT reste en mémoire. Pour tester un partenaire depuis un environnement confidentiel, définir GATEWAY_URL, INVENTORY_CLIENT_ID, INVENTORY_CLIENT_SECRET et PRODUCT_ID (produit existant). Exécuter `python lab9/oauth_check.py`. Le script vérifie le refus du scope de réservation, la lecture et le refus d’écriture. Garder les identifiants du partenaire hors du navigateur.

## Kubernetes

Créer les Secrets dans le même namespace avant le déploiement. Utiliser des valeurs correspondant à Auth et à PostgreSQL.

| Secret | Clés |
|---|---|
| inventory-db-secret | POSTGRES_PASSWORD |
| inventory-jwt-config | AUTH_JWT_SECRET, INVENTORY_JWT_ISSUER, INVENTORY_JWT_AUDIENCE |
| inventory-grpc-tls | ca.crt, tls.crt, tls.key du dossier inventory |

    kubectl create secret generic inventory-grpc-tls --from-file=.lab9-tls/inventory
    kubectl apply -f k8s/postgres-service.yaml -f k8s/postgres-deployment.json
    kubectl rollout status deployment/inventory-postgres
    kubectl apply -f k8s/inventory-service.yaml -f k8s/deployment.yaml
    kubectl rollout status deployment/inventory-deployment
    kubectl apply -f k8s/inventory-hpa.yaml
    kubectl top pods
    kubectl get hpa,deploy

Le HPA nécessite Metrics Server. Le port 50051 exige le certificat client Orders et le nom DNS inventory-service. Le port HTTP 8083 doit être protégé par HTTPS au point d’entrée hors environnement local.
