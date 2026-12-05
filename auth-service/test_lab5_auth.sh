#!/usr/bin/env bash
# ==========================================================
# LAB 5 - Tests AUTH via le Gateway collectif
# (API Gateway + Service Registry + Service Discovery)
#
# A lancer dans Git Bash depuis la racine du depot collectif :
#   bash auth-service/test_lab5_auth.sh
#
# Le script demarre le Gateway et AUTH, execute tous les
# tests, puis les arrete. Le resultat est ecrit dans
# auth-service/tests/lab5_results.log
#
# Variables configurables (Externalized Configuration) :
#   PY            interpreteur Python        (defaut: python)
#   GATEWAY_PORT  port du Gateway            (defaut: 8000, 8080 est pris par Jenkins en local)
#   AUTH_PORT     port initial d'AUTH        (defaut: 8087)
#   AUTH_PORT_2   nouveau port d'AUTH        (defaut: 9191)
#   START_GATEWAY 1 = le script lance le Gateway (defaut: 1)
# ==========================================================

PY="${PY:-python}"
GATEWAY_PORT="${GATEWAY_PORT:-8000}"
AUTH_PORT="${AUTH_PORT:-8087}"
AUTH_PORT_2="${AUTH_PORT_2:-9191}"
START_GATEWAY="${START_GATEWAY:-1}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GW="http://localhost:${GATEWAY_PORT}"
LOG_DIR="$ROOT/auth-service/tests"
LOG="$LOG_DIR/lab5_results.log"
mkdir -p "$LOG_DIR"
: > "$LOG"

PASS=0
FAIL=0
GW_PID=""
AUTH_PID=""

log() { echo "$*" | tee -a "$LOG"; }

# Appel HTTP : affiche "CODE BODY"
call() {
  local method="$1" url="$2" data="$3" token="$4"
  local args=(-s -o /tmp/lab5_body -w "%{http_code}" -X "$method" "$url")
  [ -n "$data" ] && args+=(-H "Content-Type: application/json" -d "$data")
  [ -n "$token" ] && args+=(-H "Authorization: Bearer $token")
  local code
  code=$(curl "${args[@]}")
  echo "$code $(cat /tmp/lab5_body)"
}

check() {
  local label="$1" expected="$2" result="$3"
  local code="${result%% *}"
  local body="${result#* }"
  if [ "$code" = "$expected" ]; then
    PASS=$((PASS+1)); log "[OK]   $label -> HTTP $code"
  else
    FAIL=$((FAIL+1)); log "[FAIL] $label -> HTTP $code (attendu $expected)"
  fi
  log "       $body"
}

wait_up() {
  for _ in $(seq 1 40); do
    curl -s -o /dev/null "$1" && return 0
    sleep 0.5
  done
  log "Impossible de joindre $1"; return 1
}

start_auth() {
  ( cd "$ROOT/auth-service" && PYTHONUNBUFFERED=1 exec "$PY" -m uvicorn main:app --port "$1" ) \
    >> "$LOG_DIR/auth_server.log" 2>&1 &
  AUTH_PID=$!
  wait_up "http://localhost:$1/"
}

stop_auth() {
  [ -n "$AUTH_PID" ] && kill "$AUTH_PID" 2>/dev/null
  wait "$AUTH_PID" 2>/dev/null
  AUTH_PID=""
  sleep 1
}

cleanup() {
  stop_auth
  [ -n "$GW_PID" ] && kill "$GW_PID" 2>/dev/null
}
trap cleanup EXIT

json_get() { "$PY" -c "import sys,json; print(json.loads(sys.argv[1])$2)" "$1"; }

log "=== LAB 5 - AUTH via Gateway collectif - $(date) ==="
log "Gateway: $GW | AUTH: $AUTH_PORT puis $AUTH_PORT_2"

# ---------- Demarrage ----------
if [ "$START_GATEWAY" = "1" ]; then
  ( cd "$ROOT/gateway-service" && exec "$PY" -m uvicorn main:app --port "$GATEWAY_PORT" ) \
    > "$LOG_DIR/gateway_server.log" 2>&1 &
  GW_PID=$!
fi
wait_up "$GW/" || exit 1
# Verifier que c'est bien le Gateway qui repond sur ce port
if ! curl -s "$GW/" | grep -q "API Gateway"; then
  log "Le port $GATEWAY_PORT est occupe par une autre application : choisir un autre GATEWAY_PORT"
  exit 1
fi
start_auth "$AUTH_PORT" || exit 1

# ---------- 1. Service non enregistre -> 503 ----------
log ""; log "--- 1. AUTH pas encore enregistre ---"
check "GET /auth/api/auth/me sans enregistrement" 503 "$(call GET "$GW/auth/api/auth/me")"

# ---------- 2. Registry ----------
log ""; log "--- 2. Enregistrement dans le Service Registry ---"
check "POST /registry/register auth-service" 201 \
  "$(call POST "$GW/registry/register" "{\"name\":\"auth-service\",\"address\":\"http://localhost:$AUTH_PORT\"}")"
check "GET /registry/services" 200 "$(call GET "$GW/registry/services")"

# ---------- 3. Endpoints AUTH : direct vs Gateway ----------
log ""; log "--- 3. Endpoints AUTH via le Gateway (et comparaison directe) ---"
EMAIL="lab5_$(date +%s)@example.com"
PASSWORD="Test123456"

check "REGISTER via Gateway" 201 \
  "$(call POST "$GW/auth/api/auth/register" "{\"name\":\"Lab5 Test\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
check "REGISTER doublon via Gateway" 409 \
  "$(call POST "$GW/auth/api/auth/register" "{\"name\":\"Lab5 Test\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"

R=$(call POST "$GW/auth/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")
check "LOGIN via Gateway" 200 "$(echo "$R" | sed -E 's/"token":"[^"]+"/"token":"<JWT masque>"/')"
TOKEN=$(json_get "${R#* }" "['token']")

check "LOGIN mauvais mot de passe via Gateway" 401 \
  "$(call POST "$GW/auth/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"WrongPass1\"}")"

D=$(call GET "http://localhost:$AUTH_PORT/api/auth/me" "" "$TOKEN")
G=$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")
check "ME direct (port $AUTH_PORT)" 200 "$D"
check "ME via Gateway (header Authorization transmis)" 200 "$G"
if [ "$D" = "$G" ]; then PASS=$((PASS+1)); log "[OK]   Reponse directe == reponse via Gateway"
else FAIL=$((FAIL+1)); log "[FAIL] Reponses directe et Gateway differentes"; fi

D=$(call GET "http://localhost:$AUTH_PORT/api/auth/me")
G=$(call GET "$GW/auth/api/auth/me")
check "ME sans token direct" 401 "$D"
check "ME sans token via Gateway" 401 "$G"

# ---------- 4. Service Discovery : relocalisation ----------
log ""; log "--- 4. Relocalisation d'AUTH : $AUTH_PORT -> $AUTH_PORT_2 ---"
stop_auth
check "Gateway avec ancienne adresse (AUTH arrete)" 503 "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"
start_auth "$AUTH_PORT_2" || exit 1
check "POST /registry/register nouvelle adresse" 200 \
  "$(call POST "$GW/registry/register" "{\"name\":\"auth-service\",\"address\":\"http://localhost:$AUTH_PORT_2\"}")"
check "GET /registry/services" 200 "$(call GET "$GW/registry/services")"
check "ME via Gateway, meme URL publique, AUTH sur $AUTH_PORT_2" 200 \
  "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"
check "Root AUTH via Gateway (port reel)" 200 "$(call GET "$GW/auth/")"

# ---------- 5. Logout et revocation ----------
log ""; log "--- 5. LOGOUT via Gateway ---"
check "LOGOUT via Gateway" 200 "$(call POST "$GW/auth/api/auth/logout" "" "$TOKEN")"
check "ME avec token revoque via Gateway" 401 "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"

# ---------- 6. Desenregistrement -> 503 ----------
log ""; log "--- 6. Service retire du Registry ---"
check "DELETE /registry/services/auth-service" 200 "$(call DELETE "$GW/registry/services/auth-service")"
check "Requete AUTH via Gateway apres retrait" 503 "$(call GET "$GW/auth/api/auth/me")"
check "Re-enregistrement d'AUTH" 201 \
  "$(call POST "$GW/registry/register" "{\"name\":\"auth-service\",\"address\":\"http://localhost:$AUTH_PORT_2\"}")"
check "AUTH a nouveau joignable" 401 "$(call GET "$GW/auth/api/auth/me")"

log ""
log "=== RESULTAT : $PASS OK / $FAIL FAIL ==="
log "Evenements Kafka attendus dans auth_server.log : UserRegistered, UserLoggedIn, UserLoggedOut"
grep -h "Event published\|Kafka" "$LOG_DIR/auth_server.log" | tail -5 | tee -a "$LOG"
[ "$FAIL" = "0" ]
