# Catalog Microservice - MSOA Shop

Microservice indépendant de gestion du catalogue de produits
développé dans le cadre du module MSOA.

## Technologies

Python, FastAPI, PostgreSQL, Psycopg, REST, Swagger, Kafka,
Docker, Kubernetes, NGINX, JWT, OAuth 2.0 et Keycloak.

## Progression des Labs

### LAB 1 - Domain Driven Design

Définition du Bounded Context Catalog, responsable des informations
des produits : identifiant, nom, catégorie, prix, image et description.
Les stocks et commandes sont gérés par des microservices distincts.

### LAB 2 - Building a Microservice

Développement d'une API REST avec FastAPI et SQLite pour consulter
les produits, avec documentation Swagger et intégration React.

### LAB 3 - API Contracts and Versioning

Maintien de deux versions compatibles de l'API :

- V1 : prix numérique.
- V2 : prix sous forme d'objet contenant le montant et la devise MAD.

### LAB 4 - Microservice Communication

Publication d'événements Kafka lors des consultations de produits.

- Topic : `ecommerce.events`
- Event : `ProductConsulted`
- Source : `catalog`

### LAB 5 - API Gateway and Service Discovery

Intégration de Catalog dans l'architecture globale de l'API Gateway,
point d'entrée commun des microservices.

### LAB 6 - Containerization

Conteneurisation avec Docker, gestion des dépendances,
configuration par variables d'environnement et stockage persistant.

Image publiée : `ouatile/catalog-service:1.0`.

### LAB 7 - Kubernetes and NGINX

Déploiement Kubernetes avec trois replicas, Service ClusterIP,
reverse proxy NGINX, Weighted Round Robin et validation du self-healing.

### LAB 8 - Database Migration

Migration des six produits originaux du professeur de SQLite
vers PostgreSQL avec Psycopg.

- Choix de PostgreSQL : transactions ACID et intégrité relationnelle.
- Stratégie proposée : Single Leader, réplication asynchrone,
  priorité à la cohérence en cas de partition.
- Déploiement réel : une instance PostgreSQL avec stockage persistant.
- Gestion des identifiants via Kubernetes Secrets.

Image publiée : `ouatile/catalog-service:2.0`.

### LAB 9 - Resilience and Security

#### Problem 1 - HPA

Autoscaling selon la consommation CPU :

- CPU request : 200m
- Target CPU : 70%
- Minimum replicas : 1
- Maximum replicas : 6

| Scenario | Theoretical CPU | Theoretical replicas | Observed CPU | Observed replicas |
|----------|-----------------|----------------------|--------------|-------------------|
| Regular Hours | 20% | 1 | 1% | 1 |
| Flash Sale | 90% | 4 | 219% | 6 |

Scale-Up et Scale-Down validés.
NGINX utilise désormais le Service Kubernetes au lieu des IP statiques.

#### Problem 2 - JWT

Validation locale des JWT avec RS256 et JWKS dans `security.py`.
Contrôle de la signature, de l'expiration, de l'audience et des rôles.

- Rôles : admin, customer, supplier.
- Validité configurée : 15 minutes.
- Tests de sécurité : 401, 403 et 200.
- Intégration finale avec Auth et Gateway à coordonner.

#### Problem 3 - mTLS

Communication sélectionnée : Orders et Payments.
Aucune implémentation mTLS spécifique dans Catalog.

#### Problem 4 - OAuth 2.0

Accès sécurisé des fournisseurs via Keycloak et Authorization Code
Flow avec PKCE S256.

- Realm : `msoa-shop`
- Client : `catalog-client`
- Audience : `catalog-api`
- Scopes : `catalog:create`, `catalog:update`

Ajout de `supplier_id` dans PostgreSQL pour contrôler la propriété
des produits. Le fournisseur peut créer et modifier ses propres
produits. La modification des prix reste réservée aux administrateurs.

## Architecture actuelle

```text
Frontend / API Gateway
          |
        NGINX
          |
     Catalog Service <--- Keycloak (JWT / OAuth2)
    HPA: 1-6 replicas
       |       |
 PostgreSQL   Kafka
```

Keycloak est utilisé localement pour les tests de sécurité.

## API Endpoints

| Method | Endpoint | Access |
|--------|----------|--------|
| GET | /products | Public |
| GET | /products/{id} | Public |
| GET | /v2/products | Public |
| GET | /v2/products/{id} | Public |
| POST | /products/{id}/consultations | Authenticated |
| PATCH | /products/{id}/price | Admin |
| POST | /products | Supplier/Admin + create scope |
| PUT | /products/{id} | Owner/Admin + update scope |
| GET | /docs | Swagger |

## Installation

```powershell
python -m pip install -r requirements.txt
```

Configurer les variables d'environnement :

- `CATALOG_DATABASE_URL`
- `KAFKA_BOOTSTRAP_SERVERS`
- `JWT_ISSUER`
- `JWT_AUDIENCE`
- `JWT_JWKS_URL`

Appliquer les migrations PostgreSQL :

- `migration/migrate.py` : import des données SQLite originales.
- `migration/add_supplier.sql` : propriété des produits et génération
  automatique des identifiants.

Lancer le service localement :

```powershell
python -m uvicorn main:app --port 8092
```

Swagger local : http://localhost:8092/docs

Swagger Kubernetes via NGINX : http://localhost:8088/docs

## Docker Hub

Image actuelle : `ouatile/catalog-service:3.0`

https://hub.docker.com/r/ouatile/catalog-service

## Auteur

Yousra Ouatile

Master Big Data & Data Science

Module : Microservice-Oriented Architectures (MSOA)