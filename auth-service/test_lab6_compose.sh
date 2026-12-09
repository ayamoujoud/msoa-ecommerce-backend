#!/usr/bin/env bash
# ==========================================================
# LAB 6 - Partie III : deploiement Docker Compose et validation d'AUTH
# A lancer dans Git Bash depuis la racine du depot collectif :
#   GATEWAY_PORT=8000 bash auth-service/test_lab6_compose.sh
# ==========================================================
export GATEWAY_PORT="${GATEWAY_PORT:-8080}"

IMAGE="${IMAGE:-hibahypen1/auth-service:1.0}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LOG="$ROOT/auth-service/tests/lab6_compose_results.log"
mkdir -p "$(dirname "$LOG")"; : > "$LOG"
GW="http://localhost:$GATEWAY_PORT"
BODY="$(mktemp)"
PASS=0; FAIL=0
CORE="kafka api-gateway auth-service"

log() { echo "$*" | tee -a "$LOG"; }
call() {
  local args=(-s --max-time 60 -o "$BODY" -w "%{http_code}" -X "$1" "$2")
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
ok()   { PASS=$((PASS+1)); log "[OK]   $*"; }
ko()   { FAIL=$((FAIL+1)); log "[FAIL] $*"; }
wait_registered() {
  for _ in $(seq 1 "$1"); do
    curl -s "$GW/registry/services" | grep -q '"auth-service"' && return 0
    sleep 1
  done
  return 1
}

log "=== LAB 6 - Docker Compose - $(date) ==="

# ---------- Q13a : validation ----------
log ""; log "--- docker compose config --quiet ---"
if docker compose config --quiet >> "$LOG" 2>&1; then ok "compose.yaml valide"; else ko "compose.yaml invalide"; exit 1; fi
log "       Services : $(docker compose config --services | tr '\n' ' ')"

# ---------- Q10a : recuperation depuis Docker Hub (sans code source) ----------
log ""; log "--- Image AUTH retiree localement puis recuperee depuis Docker Hub ---"
docker compose down >/dev/null 2>&1
docker rmi "$IMAGE" >/dev/null 2>&1
if docker compose pull auth-service >> "$LOG" 2>&1; then ok "docker compose pull auth-service ($IMAGE)"; else ko "pull de $IMAGE"; fi

# ---------- Q13b : une seule commande ----------
log ""; log "--- docker compose up -d --pull missing (architecture complete) ---"
if docker compose up -d --pull missing >> "$ROOT/auth-service/tests/lab6_compose_up.log" 2>&1; then
  ok "Architecture complete demarree"
else
  log "       Echec du demarrage complet (image d'un autre service indisponible ?) :"
  grep -iE "error|denied|not found|manifest" "$ROOT/auth-service/tests/lab6_compose_up.log" | tail -5 | sed 's/^/       /' | tee -a "$LOG"
  log "       -> demarrage des composants necessaires a AUTH : $CORE"
  docker compose up -d --pull missing $CORE >> "$ROOT/auth-service/tests/lab6_compose_up.log" 2>&1 && ok "Composants AUTH demarres" || { ko "Demarrage AUTH"; exit 1; }
fi
docker compose ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}' | sed 's/^/       /' | tee -a "$LOG"

# ---------- Service Discovery : auto-enregistrement ----------
log ""; log "--- Auto-enregistrement d'AUTH dans le Registry du Gateway ---"
if wait_registered 60; then ok "auth-service enregistre : $(curl -s "$GW/registry/services")"; else ko "AUTH non enregistre"; docker compose logs auth-service | tail -20 | tee -a "$LOG"; fi

# AUTH pret a repondre via le Gateway
for _ in $(seq 1 30); do [ "$(curl -s -o /dev/null -w '%{http_code}' "$GW/auth/")" = "200" ] && break; sleep 1; done
log "       Kafka-init : $(docker compose ps -a kafka-init --format '{{.Status}}')"

# ---------- Q13c : endpoints via le Gateway ----------
log ""; log "--- Endpoints AUTH via le Gateway ($GW/auth/...) ---"
EMAIL="compose_$(date +%s)@example.com"; PASSWORD="Test123456"
check "REGISTER" 201 "$(call POST "$GW/auth/api/auth/register" "{\"name\":\"Compose Test\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
R=$(call POST "$GW/auth/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")
check "LOGIN" 200 "$R"
TOKEN=$(echo "${R#* }" | sed -E 's/.*"token":"([^"]+)".*/\1/')
check "ME" 200 "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"
check "LOGOUT" 200 "$(call POST "$GW/auth/api/auth/logout" "" "$TOKEN")"
check "ME token revoque" 401 "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"
P=$(docker compose port auth-service 8081 2>/dev/null | grep -v ':0$')
[ -z "$P" ] && ok "AUTH non publie sur l'hote (acces uniquement via le Gateway)" || ko "AUTH publie sur l'hote : $P"

# ---------- Kafka ----------
log ""; log "--- Kafka (kafka:9092 dans le reseau Compose) ---"
sleep 3
EVENTS=$(MSYS_NO_PATHCONV=1 docker compose exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 --topic auth-events --from-beginning --timeout-ms 10000 2>/dev/null)
N=$(echo "$EVENTS" | grep -c '"event_type"')
echo "$EVENTS" | grep -o '"event_type": *"[A-Za-z]*"' | sed 's/^/       /' | tee -a "$LOG"
[ "$N" -ge 3 ] && ok "$N evenements AUTH relus (replay)" || ko "Evenements Kafka manquants ($N)"
MSYS_NO_PATHCONV=1 docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --describe --topic auth-events 2>/dev/null | head -1 | sed 's/^/       /' | tee -a "$LOG"

# ---------- Redemarrage du Gateway : registry vide puis re-enregistrement ----------
log ""; log "--- Redemarrage du Gateway (registry en memoire) ---"
docker compose restart api-gateway >/dev/null 2>&1
sleep 2
log "       Registry juste apres redemarrage : $(curl -s "$GW/registry/services")"
if wait_registered 45; then ok "AUTH s'est re-enregistre automatiquement"; else ko "Pas de re-enregistrement"; fi

# ---------- Q12 : persistance ----------
log ""; log "--- Persistance : docker compose down puis up (volumes conserves) ---"
docker compose down >/dev/null 2>&1
log "       Volumes : $(docker volume ls --format '{{.Name}}' | grep -E 'auth_data|kafka_data' | tr '\n' ' ')"
docker compose up -d $CORE >/dev/null 2>&1
wait_registered 60
check "LOGIN apres recreation des conteneurs" 200 "$(call POST "$GW/auth/api/auth/login" "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")"
check "Token revoque toujours refuse" 401 "$(call GET "$GW/auth/api/auth/me" "" "$TOKEN")"
sleep 3
N2=$(MSYS_NO_PATHCONV=1 docker compose exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 --topic auth-events --from-beginning --timeout-ms 10000 2>/dev/null | grep -c '"event_type"')
[ "$N2" -gt "$N" ] && ok "Evenements Kafka conserves apres recreation ($N2)" || ko "Evenements Kafka perdus ($N2)"

docker compose logs --no-color auth-service api-gateway kafka-init > "$ROOT/auth-service/tests/lab6_compose_containers.log" 2>&1
docker compose down >/dev/null 2>&1
log ""; log "=== RESULTAT : $PASS OK / $FAIL FAIL ==="
[ "$FAIL" = "0" ]
