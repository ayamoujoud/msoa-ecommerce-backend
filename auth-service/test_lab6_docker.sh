#!/usr/bin/env bash
# ==========================================================
# LAB 6 - Build, test et publication de l'image AUTH
# A lancer dans Git Bash depuis la racine du depot collectif :
#   bash auth-service/test_lab6_docker.sh
# Variables : IMAGE (defaut hibahypen1/auth-service:1.0),
#             HOST_PORT (defaut 8087), PUSH=1 pour publier.
# ==========================================================
IMAGE="${IMAGE:-hibahypen1/auth-service:1.0}"
HOST_PORT="${HOST_PORT:-8087}"
NAME=auth-test
VOLUME=auth-data
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/auth-service/tests/lab6_results.log"
mkdir -p "$(dirname "$LOG")"; : > "$LOG"
BODY="$(mktemp)"
PASS=0; FAIL=0
URL="http://localhost:$HOST_PORT"

log() { echo "$*" | tee -a "$LOG"; }
call() {
  local args=(-s -o "$BODY" -w "%{http_code}" -X "$1" "$2")
  [ -n "$3" ] && args+=(-H "Content-Type: application/json" -d "$3")
  [ -n "$4" ] && args+=(-H "Authorization: Bearer $4")
  echo "$(curl "${args[@]}") $(cat "$BODY")"
}
check() {
  local code="${3%% *}"
  if [ "$code" = "$2" ]; then PASS=$((PASS+1)); log "[OK]   $1 -> HTTP $code"
  else FAIL=$((FAIL+1)); log "[FAIL] $1 -> HTTP $code (attendu $2)"; fi
  log "       $(echo "${3#* }" | sed -E 's/"token":"[^"]+"/"token":"<JWT masque>"/')"
}
wait_up() { for _ in $(seq 1 60); do curl -s -o /dev/null "$URL/" && return 0; sleep 1; done; return 1; }
run_container() {
  docker rm -f "$NAME" >/dev/null 2>&1
  docker run -d --name "$NAME" \
    --network "$NET" \
    -p "$HOST_PORT:8081" \
    --env-file "$ROOT/auth-service/.env" \
    -e KAFKA_BOOTSTRAP_SERVERS=kafka:19092 \
    -v "$VOLUME:/app/data" \
    "$IMAGE" >/dev/null
  wait_up
}

log "=== LAB 6 - AUTH en conteneur - $(date) ==="

# ---------- Q9a : build ----------
log ""; log "--- Build : docker build -t $IMAGE auth-service ---"
if docker build -t "$IMAGE" "$ROOT/auth-service" > "$ROOT/auth-service/tests/lab6_build.log" 2>&1; then
  PASS=$((PASS+1)); log "[OK]   Image construite"
else
  FAIL=$((FAIL+1)); log "[FAIL] Build echoue (voir tests/lab6_build.log)"; tail -20 "$ROOT/auth-service/tests/lab6_build.log" | tee -a "$LOG"; exit 1
fi
log "       $(docker image ls "$IMAGE" --format 'Taille : {{.Size}}')"
log "       Base : $(docker image ls python:3.13-slim --format '{{.Repository}}:{{.Tag}} = {{.Size}}')"

# Aucun secret ni base dans l'image
FILES=$(docker run --rm --entrypoint ls "$IMAGE" -a /app | tr '\n' ' ')
log "       Contenu de /app : $FILES"
if echo "$FILES" | grep -qE '\.env|auth\.db|\.venv'; then FAIL=$((FAIL+1)); log "[FAIL] Fichier sensible dans l'image"
else PASS=$((PASS+1)); log "[OK]   Ni .env, ni auth.db, ni .venv dans l'image"; fi
log "       Utilisateur : $(docker run --rm --entrypoint whoami "$IMAGE")"
log "       EXPOSE : $(docker image inspect "$IMAGE" --format '{{json .Config.ExposedPorts}}')"

# ---------- Q9b : run (meme reseau que Kafka) ----------
NET=$(docker inspect kafka --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' 2>/dev/null)
[ -z "$NET" ] && NET=bridge
log ""; log "--- Run : docker run -d --name $NAME --network $NET -p $HOST_PORT:8081 --env-file auth-service/.env -e KAFKA_BOOTSTRAP_SERVERS=kafka:19092 -v $VOLUME:/app/data $IMAGE ---"
if run_container; then PASS=$((PASS+1)); log "[OK]   Conteneur demarre"; else FAIL=$((FAIL+1)); log "[FAIL] Conteneur injoignable"; docker logs "$NAME" 2>&1 | tail -20 | tee -a "$LOG"; exit 1; fi
check "GET / (service en conteneur)" 200 "$(call GET "$URL/")"

# ---------- Q9c : endpoints REST ----------
log ""; log "--- Endpoints REST dans le conteneur ---"
EMAIL="lab6_$(date +%s)@example.com"; PASSWORD="Test123456"
check "REGISTER" 201 "$(call POST "$URL/api/auth/register" "{\"name\":\"Lab6 Test\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
check "REGISTER doublon" 409 "$(call POST "$URL/api/auth/register" "{\"name\":\"Lab6 Test\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
R=$(call POST "$URL/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")
check "LOGIN" 200 "$R"
TOKEN=$(echo "${R#* }" | sed -E 's/.*"token":"([^"]+)".*/\1/')
check "LOGIN mauvais mot de passe" 401 "$(call POST "$URL/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"WrongPass1\"}")"
check "ME avec token" 200 "$(call GET "$URL/api/auth/me" "" "$TOKEN")"
check "ME sans token" 401 "$(call GET "$URL/api/auth/me")"
check "LOGOUT" 200 "$(call POST "$URL/api/auth/logout" "" "$TOKEN")"
check "ME token revoque" 401 "$(call GET "$URL/api/auth/me" "" "$TOKEN")"

# ---------- Kafka depuis le conteneur ----------
sleep 2
log ""; log "--- Kafka (conteneur kafka existant, kafka:19092) ---"
EV=$(docker logs "$NAME" 2>&1 | grep "Event published")
echo "$EV" | sed 's/^/       /' | tee -a "$LOG"
if [ "$(echo "$EV" | grep -c 'Event published')" -ge 3 ]; then PASS=$((PASS+1)); log "[OK]   UserRegistered, UserLoggedIn, UserLoggedOut publies"
else FAIL=$((FAIL+1)); log "[FAIL] Evenements Kafka manquants"; fi

# ---------- Q12 : persistance ----------
log ""; log "--- Persistance : suppression puis recreation du conteneur (volume $VOLUME) ---"
docker rm -f "$NAME" >/dev/null
run_container
check "LOGIN apres recreation (utilisateur conserve)" 200 "$(call POST "$URL/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
check "Token revoque toujours refuse" 401 "$(call GET "$URL/api/auth/me" "" "$TOKEN")"
docker rm -f "$NAME" >/dev/null

# ---------- Q10a : publication ----------
if [ "$PUSH" = "1" ] && [ "$FAIL" = "0" ]; then
  log ""; log "--- Publication : docker push $IMAGE ---"
  if docker push "$IMAGE" > "$ROOT/auth-service/tests/lab6_push.log" 2>&1; then
    PASS=$((PASS+1)); log "[OK]   Image publiee : $(grep -o 'digest: [^ ]*' "$ROOT/auth-service/tests/lab6_push.log")"
  else
    FAIL=$((FAIL+1)); log "[FAIL] Push echoue"; tail -5 "$ROOT/auth-service/tests/lab6_push.log" | tee -a "$LOG"
  fi
fi

log ""; log "=== RESULTAT : $PASS OK / $FAIL FAIL ==="
[ "$FAIL" = "0" ]
