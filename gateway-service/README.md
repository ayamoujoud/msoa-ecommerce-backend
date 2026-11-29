# LAB 5 — API Gateway & Service Discovery

## Objectif

Mettre en place un point d'entrée unique pour les microservices de notre plateforme e-commerce, puis ajouter un mécanisme de Service Discovery permettant de retrouver dynamiquement leurs adresses.

## Travail réalisé

- Création du microservice `gateway-service` avec Python, FastAPI et HTTPX.
- Configuration du Gateway sur le port `8080`.
- Implémentation d'un reverse proxy HTTP avec routage statique.
- Routage Catalog : `/catalog/{path}` vers `http://localhost:8082/{path}`.
- Conservation de la méthode HTTP, du corps de la requête, des paramètres et des principaux en-têtes.
- Transmission du code HTTP et du corps de la réponse du microservice.
- Test réussi avec Catalog :
  - Direct : `http://localhost:8082/products`
  - Via Gateway : `http://localhost:8080/catalog/products`
  - Résultat : mêmes 6 produits.

## Démarrer le Gateway

Installer les dépendances :

```powershell
pip install -r requirements.txt
```

Lancer depuis le dossier `gateway-service` :

```powershell
python -m uvicorn main:app --reload --port 8080
```

## Travail restant — À compléter par le groupe

- Ajouter les routes des autres microservices.
- Tester le Gateway avec au moins deux microservices différents.
- Relier le frontend React au Gateway.
- Ajouter un Service Registry en mémoire.
- Implémenter `POST /registry/register`.
- Implémenter `GET /registry/services`.
- Remplacer les adresses statiques par la résolution dynamique.
- Retour
## Service Orders (Hiba Mhada)

- Route ajoutée : `/orders/{path}` vers `http://localhost:8084/{path}`.
- Exemple : `GET http://localhost:8080/orders/api/orders?userId=test`.
- Tests effectués (direct sur 8084 puis via gateway sur 8080) :
  - `GET /health` : même réponse.
  - `GET /api/orders?userId=test` : même réponse (paramètres de requête conservés).
  - `POST /api/orders` avec corps invalide : même code 400 et même JSON d'erreur.
  - Orders arrêté : la gateway renvoie 503.

## Service Registry en mémoire (Hiba Mhada)

- Fichier : `gateway-service/registry.py` (routeur FastAPI inclus dans `main.py`).
- Structure : dictionnaire en mémoire `nom logique -> adresse`.
- `POST /registry/register` : corps JSON `{"name": "catalog-service", "address": "http://localhost:8082"}`. Renvoie 201 (nouveau service) ou 200 (adresse mise à jour), et 400 si `name` ou `address` est invalide.
- `GET /registry/services` : renvoie tous les services enregistrés et leurs adresses.
- `GET /registry/services/{name}` : renvoie l'adresse d'un service (404 s'il n'est pas enregistré).
- `DELETE /registry/services/{name}` : retire un service du registry (404 s'il n'est pas enregistré).
- `get_address(name)` (dans `registry.py`) : fonction utilisée pour la résolution dynamique, renvoie `None` si le service n'est pas enregistré.
- Script `register-services.ps1` : enregistre les 6 services (`auth-service`, `catalog-service`, `inventory-service`, `orders-service`, `payments-service`, `shipping-service`) avec leurs ports. À relancer après chaque redémarrage de la gateway (registry en mémoire).
- Tests effectués : enregistrement de `catalog-service`, consultation, changement d'adresse (8082 vers 9192), consultation d'un service, suppression, requêtes invalides (400, 404), enregistrement des 6 services par le script.
