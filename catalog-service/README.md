# Catalog Microservice - MSOA Shop

Microservice indépendant de gestion du catalogue de produits,
développé dans le cadre du module MSOA.

## Technologies utilisées

- Python et FastAPI
- PostgreSQL (anciennement SQLite)
- Psycopg
- REST API et Swagger
- Apache Kafka
- Docker et Docker Hub
- Kubernetes
- NGINX

## LAB 1 - Domain Driven Design

Le Catalog Service représente un Bounded Context responsable
des informations commerciales des produits :

- Identifiant
- Nom
- Catégorie
- Prix
- Description
- Image

La gestion des stocks appartient à Inventory Service.
La gestion des commandes appartient à Orders Service.

Chaque microservice possède ses propres responsabilités
et ses propres données.

## LAB 2 - Building a Microservice

Développement du Catalog Service avec FastAPI et SQLite.

Fonctionnalités :

- Consultation de la liste des produits.
- Consultation d'un produit par son identifiant.
- Documentation automatique avec Swagger.
- Intégration avec le frontend React.
- Gestion des erreurs HTTP.

## LAB 3 - API Contracts and Versioning

Mise en place de deux versions de l'API REST.

### API V1

Le prix est représenté par une valeur numérique.

```json
{
  "price": 8499
}
```

### API V2

Le prix est représenté par un objet contenant
le montant et la devise.

```json
{
  "price": {
    "amount": 8499,
    "currency": "MAD"
  }
}
```

La version V1 est conservée pour assurer
la compatibilité avec les anciens clients.

## LAB 4 - Microservice Communication

Intégration d'Apache Kafka pour la communication
événementielle entre microservices.

Catalog Service joue le rôle de Kafka Producer.

- Topic : `ecommerce.events`
- Event : `ProductConsulted`
- Source : `catalog`

Structure de l'événement :

```json
{
  "eventId": "uuid",
  "eventType": "ProductConsulted",
  "source": "catalog",
  "productId": 1,
  "timestamp": "ISO-8601"
}
```

L'événement est publié lors d'une requête POST
de consultation d'un produit.

## LAB 5 - API Gateway and Service Discovery

Intégration du Catalog Service avec l'API Gateway
du projet e-commerce.

L'API Gateway fournit un point d'entrée commun
pour accéder aux différents microservices.

Le Gateway est géré séparément du Catalog Service.

## LAB 6 - Containerization

Conteneurisation du Catalog Service avec Docker.

- Création du Dockerfile.
- Gestion des dépendances avec requirements.txt.
- Exclusion des fichiers inutiles avec .dockerignore.
- Configuration de Kafka avec des variables d'environnement.
- Persistance des données initialement assurée
  par un volume Docker SQLite.
- Publication de l'image sur Docker Hub.

Image initiale :

```text
ouatile/catalog-service:1.0
```

## LAB 7 - Kubernetes and NGINX

Orchestration du Catalog Service avec Kubernetes.

- Deployment avec 3 replicas.
- Service Kubernetes de type ClusterIP.
- Reverse proxy NGINX.
- Weighted Round Robin avec les poids 1, 2 et 3.
- Test de répartition des requêtes.
- Test de self-healing après suppression d'un pod.
- Communication avec Kafka dans Kubernetes.

Les adresses IP statiques de NGINX doivent être
actualisées lorsque les pods changent d'adresse.

## LAB 8 - Database Migration

### Choix de PostgreSQL

PostgreSQL a été choisi pour :

- La structure relationnelle des données du catalogue.
- Les transactions ACID.
- Les contraintes d'intégrité.
- La précision des prix avec le type NUMERIC.
- La prise en charge des accès concurrents.

### Stratégie de réplication

- Architecture proposée : Single Leader.
- Réplication proposée : Asynchronous.
- Priorité CAP : privilégier la cohérence
  en cas de partition réseau.

La réplication asynchrone peut entraîner un retard
des répliques et une perte de transactions récentes
lors d'un basculement.

Le déploiement actuel utilise une seule instance
PostgreSQL. La réplication reste un choix architectural.

### Migration des données

Migration des 6 produits originaux fournis
par le professeur depuis SQLite vers PostgreSQL.

- Script de migration Python : migration/migrate.py.
- Remplacement de sqlite3 par Psycopg.
- Conservation des identifiants et données originales.
- Conservation des API V1 et V2.
- Conservation de la communication Kafka.

### Déploiement PostgreSQL

- PostgreSQL sous Docker avec volume persistant.
- PostgreSQL sous Kubernetes avec PVC.
- Kubernetes Secret pour les identifiants de connexion.
- Base PostgreSQL commune aux 3 replicas Catalog.
- Nouvelle image Docker version 2.0.

## Architecture actuelle

```text
Frontend React
      |
 API Gateway
      |
    NGINX
      |
  Catalog Service
  (3 replicas)
      |
  PostgreSQL

Catalog Service ---> Kafka ---> Consumers
```

Le Gateway appartient à l'architecture globale du projet.
Le chemin directement testé est NGINX vers Catalog.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /products | Liste des produits V1 |
| GET | /products/{id} | Produit V1 |
| GET | /v2/products | Liste des produits V2 |
| GET | /v2/products/{id} | Produit V2 |
| POST | /products/{id}/consultations | Publication Kafka |
| GET | /docs | Documentation Swagger |

## Installation et exécution locale

Prérequis :

- Python
- PostgreSQL
- Kafka pour la publication des événements

Installer les dépendances :

```powershell
python -m pip install -r requirements.txt
```

Configurer la connexion PostgreSQL :

```powershell
$env:CATALOG_DATABASE_URL = "postgresql://USER:PASSWORD@localhost:5433/catalog_db"
```

Placer le fichier SQLite original du professeur
dans `migration/catalog.db`, puis lancer la migration :

```powershell
python migration/migrate.py
```

Démarrer Catalog Service :

```powershell
python -m uvicorn main:app --port 8082
```

Swagger :

http://localhost:8082/docs

## Docker Hub

Image actuelle :

```text
ouatile/catalog-service:2.0
```

Repository :

https://hub.docker.com/r/ouatile/catalog-service

## Structure principale du projet

```text
catalog-service/
├── main.py
├── kafka_producer.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
├── deployment.yaml
├── service.yaml
├── postgres.yaml
├── nginx.conf
├── nginx-configmap.yaml
├── nginx-deployment.yaml
├── nginx-service.yaml
├── migration/
│   ├── migrate.py
│   ├── schema.sql
│   └── seed.sql
└── README.md
```

## Tests et validation

- API REST V1 et V2 : validées.
- Publication des événements Kafka : validée.
- Dockerisation : validée.
- Kubernetes avec 3 replicas : validé.
- Load Balancing NGINX : validé.
- Self-healing Kubernetes au Lab 7 : validé.
- Migration des 6 produits : validée.
- Connexion FastAPI avec PostgreSQL : validée.
- Persistance PostgreSQL après redémarrage : validée.

## Auteur

Yousra Ouatile

Master Big Data & Data Science

Module : Microservice-Oriented Architectures (MSOA)