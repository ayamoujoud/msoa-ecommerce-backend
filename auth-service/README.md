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
