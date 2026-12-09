# Auth Service — Hiba OUAFI

Microservice d'authentification (FastAPI, SQLite, JWT HS256, Argon2).

| Endpoint | Rôle |
|---|---|
| `POST /api/auth/register` | Inscription (201, 409 si email déjà utilisé) |
| `POST /api/auth/login` | Connexion, renvoie `{user, token}` |
| `GET /api/auth/me` | Profil de l'utilisateur du token |
| `POST /api/auth/logout` | Révocation du token (`jti`) |
| `GET /` | État du service |

## Lancement

```bash
cd auth-service
python -m venv .venv
source .venv/Scripts/activate        # Git Bash (Windows)
pip install -r requirements.txt
cp .env.example .env                 # puis renseigner AUTH_JWT_SECRET
python -m uvicorn main:app --reload --port 8081
```

Port prévu : `8081`. Si ce port est déjà pris en local (Kafka UI, par exemple), lancer AUTH sur un autre port (`--port 8087`) et enregistrer cette adresse dans le Registry : aucun code ne change.

## LAB 4 — Kafka Event Streaming

- `events.py` : Producer `confluent-kafka` (`acks=all`, idempotence) qui publie sur le topic `auth-events` (3 partitions, rétention 7 jours), avec `user_id` comme clé.
- Événements : `UserRegistered`, `UserLoggedIn`, `UserLoggedOut` (publié une seule fois par token révoqué).
- Contrat : `{event_id, event_type, event_version, source, timestamp, data: {user_id}}`. Ni email, ni mot de passe, ni token.
- Si Kafka est indisponible, l'erreur est journalisée et l'API REST continue de répondre.
- `analytics_consumer.py` : Consumer de démonstration (commit manuel des offsets, replay avec un nouveau groupe : `python analytics_consumer.py analytics-replay-v2`).

## LAB 5 — Intégration au Gateway et au Service Registry

AUTH est joint via le Gateway collectif avec le préfixe `/auth`. Le Gateway retire ce préfixe, donc le contrat REST d'AUTH ne change pas.

| Opération | Direct | Via Gateway |
|---|---|---|
| Register | `/api/auth/register` | `/auth/api/auth/register` |
| Login | `/api/auth/login` | `/auth/api/auth/login` |
| Me | `/api/auth/me` | `/auth/api/auth/me` |
| Logout | `/api/auth/logout` | `/auth/api/auth/logout` |

Il y a deux façons d'enregistrer AUTH :

- **Manuel** (comme dans l'énoncé) : `POST /registry/register` avec `{"name": "auth-service", "address": "http://localhost:8081"}`
- **Auto-enregistrement** : définir `REGISTRY_URL` et `SERVICE_ADDRESS` dans `.env`. Au démarrage, AUTH s'enregistre lui-même. Si le Gateway est absent, AUTH démarre quand même.

Côté frontend, `src/config/backend.js` utilise `GATEWAY_URL` avec `AUTH: `${GATEWAY_URL}/auth``. Les requêtes `/api/auth/...` passent donc par le Gateway. Le CORS est géré par AUTH : la requête preflight `OPTIONS` est transmise par le Gateway.

### Tests automatisés

Depuis la racine du dépôt, dans Git Bash et avec le venv d'AUTH activé (il faut aussi `httpx` pour le Gateway) :

```bash
bash auth-service/test_lab5_auth.sh
# ports configurables : GATEWAY_PORT=8080 AUTH_PORT=8087 AUTH_PORT_2=9191 bash auth-service/test_lab5_auth.sh
```

Le script vérifie :
- le 503 avant l'enregistrement ;
- `register` et `services` du Registry ;
- les 4 endpoints via le Gateway, avec la comparaison directe / Gateway ;
- la transmission du header `Authorization` ;
- la relocalisation `8087 → 9191` sans modifier le Gateway ;
- la révocation du token ;
- le `DELETE` du Registry → 503, puis le ré-enregistrement.

Le résultat est enregistré dans `tests/lab5_results.log`.

### Résultats obtenus (2 décembre 2026, Windows)

- `tests/lab5_results.log` : **23 OK / 0 FAIL**. Gateway collectif sur `8000`, AUTH relocalisé de `8087` vers `9191`.
- `tests/kafka_check.log` : `UserRegistered`, `UserLoggedIn` et `UserLoggedOut` ont été publiés via le Gateway, puis relus avec un nouveau groupe (replay). On peut relancer la vérification avec `python auth-service/tests/kafka_check.py`.
- `tests/kafka_config.log` : `auth-events` compte 3 partitions, `retention.ms=604800000` (7 jours).

Ports utilisés sur ce poste :
- `8080` est occupé par Jenkins, d'où le `WinError 10013`. Le Gateway tourne donc sur `8000`.
- `8081` est occupé par Flink, et Kafka UI est sur `8082`. AUTH tourne donc sur `8087`.

Grâce au Service Registry, il suffit d'enregistrer la bonne adresse ; aucun code n'est modifié.

### Externalized Configuration (question 6)

Les valeurs qui changent selon l'environnement (secret JWT, durée du token, chemin de la base, origines CORS, broker et topic Kafka, adresse du Registry, nom logique et adresse du service) sont lues depuis les variables d'environnement. `.env.example` documente ces variables sans secret. Appliqué dès le départ, ce pattern évite de modifier le code quand un port ou une adresse change. Avec le Service Discovery, plus aucune adresse n'est codée en dur entre les services.

### Point ouvert avec Analytics

AUTH publie sur `auth-events` (champ `event_type`). Le service Analytics collectif écoute `ecommerce.events` (champ `eventType`). Les deux topics coexistent sur le même broker. Il reste à choisir, avec la responsable d'Analytics, entre deux options : abonner Analytics à `auth-events`, ou unifier le contrat.


## LAB 6 — Conteneurisation

### Partie I — Analyse

1. **Une VM par microservice résout la portabilité, pas le problème de fond.** Chaque service serait livré avec son OS, son runtime et ses dépendances : on n'installe plus rien à la main sur le serveur. En revanche, il faut toujours construire, patcher et maintenir un OS complet par service. Avec six services, le Gateway et l'infrastructure (Kafka, RabbitMQ), cela fait une dizaine d'OS à gérer.
2. **Limites des VM :**
   - **Ressources :** chaque VM embarque un noyau, un OS invité et de la RAM réservée (de l'ordre du Go), même pour un service FastAPI qui consomme quelques dizaines de Mo.
   - **Démarrage :** une VM démarre un OS complet, ce qui prend des dizaines de secondes à plusieurs minutes.
   - **Scalabilité :** ajouter une instance revient à créer une nouvelle VM. C'est lourd, lent et coûteux sur un matériel limité, alors que le nombre d'instances doit augmenter.
3. **Alternative : les conteneurs Docker.** Les conteneurs partagent le noyau de l'hôte et n'embarquent que le runtime et l'application. Chaque service reste isolé (processus, système de fichiers, réseau), et son image reste portable : elle tourne à l'identique partout où Docker est installé. On démarre une instance en une seconde environ, pour quelques dizaines de Mo, et on peut en lancer beaucoup sur une seule machine. Docker Compose orchestre l'ensemble de la plateforme.

### Partie II — Dockerfile d'AUTH

| Question | Réponse |
|---|---|
| 4a. Runtime | Python 3.13. Dépendances (`requirements.txt`, versions figées) : FastAPI, Uvicorn, PyJWT, pwdlib/Argon2, python-dotenv, email-validator, confluent-kafka. Infrastructure : un broker Kafka |
| 4b. Image de base | `python:3.13-slim` : même version qu'en développement, environ 4 à 5 fois plus légère que `python:3.13`, et basée sur Debian/glibc. On évite Alpine (musl) : les wheels précompilés de `confluent-kafka` (librdkafka) et d'`argon2-cffi` sont prévus pour glibc, et sous Alpine il faudrait tout compiler |
| 4c | `FROM python:3.13-slim` |
| 5a. Fichiers nécessaires | `main.py`, `events.py`, `requirements.txt` (et `analytics_consumer.py`, outil de démonstration) |
| 5b. `.dockerignore` | `.env` (secret JWT : ne doit jamais se retrouver dans une image publiée sur Docker Hub), `auth.db` (données locales, qui vivent dans un volume), `.venv` (binaires Windows, inutilisables sous Linux et volumineux), `__pycache__`, `tests/`, `.git`. Un contexte de build plus petit donne un build plus rapide et une image sans fuite de données |
| 5c | `WORKDIR /app` |
| 6a | `pip install --no-cache-dir -r requirements.txt` |
| 6b | **Avant** le code. Docker met chaque instruction en cache sous forme de couche. Si l'on copie d'abord `requirements.txt` puis qu'on installe, la couche `pip install` reste en cache tant que les dépendances ne changent pas. Modifier `main.py` ne relance donc pas l'installation (build de quelques secondes au lieu de plusieurs minutes) |
| 6c | `COPY requirements.txt .`, puis `RUN pip install ...`, puis `COPY main.py events.py analytics_consumer.py ./` |
| 7a | AUTH écoute sur `8081`, d'où `EXPOSE 8081` |
| 7b | `CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8081"]`. `0.0.0.0` est obligatoire : avec `127.0.0.1`, le service ne serait joignable que depuis l'intérieur du conteneur |
| 7c | **Non.** `EXPOSE` ne fait que documenter le port, il ne publie rien. Pour accéder au service depuis l'hôte, il faut publier le port avec `-p 8087:8081` (ou `ports:` dans Compose). Entre conteneurs d'un même réseau, le port est joignable sans publication |
| 8a | Non : Python est interprété, il n'y a pas de phase de compilation. Les dépendances natives arrivent déjà compilées (wheels) |
| 8b | Gain négligeable. Un multi-stage sert à jeter les outils de build (compilateur, SDK, sources). Ici, `pip` installe des wheels précompilés sans compilateur : l'image finale contiendrait exactement la même chose. On garde donc un seul étage, en optimisant avec `slim`, `--no-cache-dir`, `.dockerignore` et l'ordre des couches. Le conteneur tourne avec un utilisateur non-root |
| 9a | `docker build -t hibahypen1/auth-service:1.0 auth-service` |
| 9b | `docker run -d --name auth -p 8087:8081 --env-file auth-service/.env -v auth-data:/app/data hibahypen1/auth-service:1.0` (le secret JWT est fourni au lancement, pas dans l'image) |
| 9c | Script `test_lab6_docker.sh` : build, absence de secret dans l'image, endpoints REST, Kafka, persistance, puis push. Résultat dans `tests/lab6_results.log` |

### Partie III — Docker Compose

- **10a.** `docker tag` / `docker build -t hibahypen1/auth-service:1.0`, puis `docker login` et `docker push hibahypen1/auth-service:1.0`. Le dépôt Docker Hub est public, donc l'équipe peut faire `docker pull hibahypen1/auth-service:1.0` sans le code source.
- **10b.** Composants : Kafka, RabbitMQ, API Gateway, AUTH, Catalog, Inventory, Orders, Payments et Shipping. Dans `compose.yaml`, chaque service est référencé avec `image:` et non `build:`. Pour AUTH, j'ai ajouté le bloc `auth-service` et le broker Kafka, qui manquait.
- **11a.** **Non** : dans un conteneur, `localhost` désigne le conteneur lui-même. Compose crée un réseau commun avec un DNS interne, et chaque conteneur joint les autres par leur **nom de service**. La configuration d'AUTH a été adaptée sans toucher au code (variables d'environnement du LAB 5) :
  - `KAFKA_BOOTSTRAP_SERVERS=kafka:9092` ;
  - `REGISTRY_URL=http://api-gateway:8080` ;
  - `SERVICE_ADDRESS=http://auth-service:8081`.

  AUTH s'enregistre lui-même dans le Registry. Il réessaie tant que le Gateway n'est pas prêt, puis se ré-enregistre toutes les 30 s, puisque le Registry est en mémoire.
- **11b.** Seul le **Gateway** doit être joignable de l'extérieur : c'est le point d'entrée unique du frontend. Son port est `${GATEWAY_PORT:-8080}:8080`, configurable car 8080 est déjà pris par Jenkins sur mon poste. AUTH et Kafka **ne sont pas publiés** : AUTH n'est accessible que via `/auth/...`, ce qui réduit la surface d'exposition. Les interfaces d'administration (RabbitMQ 15672) peuvent être publiées pour le développement.
- **Ordre de démarrage.** `depends_on` ne garantit que le lancement, pas la disponibilité. Kafka a donc un healthcheck. Un conteneur `kafka-init` crée les topics `auth-events` et `ecommerce.events` (3 partitions, 7 jours de rétention) une fois le broker sain. AUTH ne démarre qu'après (`condition: service_completed_successfully`). Sans cela, le premier événement (`UserRegistered`) était perdu, car il était publié avant que le broker soit prêt.
- **12a.** Doivent survivre à la suppression des conteneurs : la base SQLite d'AUTH (utilisateurs et jetons révoqués) et les journaux Kafka (rétention de 7 jours, nécessaire au replay du LAB 4).
- **12b.** Volumes nommés `auth_data:/app/data` et `kafka_data:/var/lib/kafka/data`.
- **13a.** `docker compose config --quiet`
- **13b.** `docker compose up -d --pull missing`
- **13c.** Script `test_lab6_compose.sh`. Il réalise les étapes suivantes :
  - suppression de l'image locale, puis `pull` depuis Docker Hub ;
  - démarrage, puis auto-enregistrement d'AUTH ;
  - test des 4 endpoints via le Gateway ;
  - lecture des événements Kafka ;
  - redémarrage du Gateway, suivi du ré-enregistrement automatique d'AUTH ;
  - `down` puis `up` pour vérifier que les données sont conservées.

  Résultat dans `tests/lab6_compose_results.log`.
