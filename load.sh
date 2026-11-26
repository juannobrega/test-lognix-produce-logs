#!/usr/bin/env bash
# Chama os endpoints em loop, misturando sucesso e erro.
# uso: ./load.sh [base_url] [iteracoes] [pausa_segundos]
set -u
BASE="${1:-http://127.0.0.1:2222}"
ITERATIONS="${2:-50}"
SLEEP="${3:-0.5}"

ENDPOINTS=(
  "/logs/debug" "/logs/info" "/logs/warning" "/logs/error" "/logs/critical"
  "/logs/burst?count=30&error_rate=0.25" "/logs/access-pattern?count=15"
  "/errors/unhandled" "/errors/zero-division" "/errors/type-error"
  "/errors/validation" "/errors/database" "/errors/timeout" "/errors/chain"
  "/errors/flaky?failure_rate=0.5" "/errors/auth?attempts=4"
  "/errors/http/404" "/errors/http/500" "/errors/http/503"
  "/errors/slow?seconds=1.5" "/health"
)

for ((i = 1; i <= ITERATIONS; i++)); do
  endpoint="${ENDPOINTS[$((RANDOM % ${#ENDPOINTS[@]}))]}"
  status=$(curl -s -o /dev/null -w "%{http_code}" "${BASE}${endpoint}")
  printf "[%03d/%03d] %-45s -> %s\n" "$i" "$ITERATIONS" "$endpoint" "$status"
  sleep "$SLEEP"
done
