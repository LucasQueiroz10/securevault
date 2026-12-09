#!/usr/bin/env bash
# Verifica a stack de observabilidade de ponta a ponta: a API gera métricas e
# logs, o Prometheus coleta as métricas, o Alloy leva os logs ao Loki, e o
# Grafana tem o dashboard e as duas fontes de dados funcionando.
#
# Uso: bash scripts/observability-check.sh
# Requer a stack no ar:
#   docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --wait
# A senha do Grafana vem de GRAFANA_ADMIN_PASSWORD (ambiente ou .env).
set -euo pipefail

api_url="${API_URL:-http://127.0.0.1:8000}"
prometheus_url="${PROMETHEUS_URL:-http://127.0.0.1:9090}"
grafana_url="${GRAFANA_URL:-http://127.0.0.1:3000}"
python_bin="${PYTHON:-python3}"

if [ -z "${GRAFANA_ADMIN_PASSWORD:-}" ] && [ -f .env ]; then
  GRAFANA_ADMIN_PASSWORD="$(sed -n 's/^GRAFANA_ADMIN_PASSWORD=//p' .env)"
fi
grafana_auth="admin:${GRAFANA_ADMIN_PASSWORD:?defina GRAFANA_ADMIN_PASSWORD}"

ok() { echo "OK: $1"; }

# eventually <descrição> <comando>: repete por até 90 s, porque coleta e envio
# de logs acontecem em intervalos.
eventually() {
  local description="$1"
  shift
  for _ in $(seq 1 45); do
    if "$@" > /dev/null 2>&1; then
      ok "$description"
      return 0
    fi
    sleep 2
  done
  echo "FALHOU: $description"
  exit 1
}

json_check() { "$python_bin" -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if ($1) else 1)"; }

prometheus_target_up() {
  curl -fsS "${prometheus_url}/api/v1/targets" \
    | json_check "any(t['labels']['job']=='securevault-api' and t['health']=='up' for t in d['data']['activeTargets'])"
}

prometheus_has_requests() {
  curl -fsS -G "${prometheus_url}/api/v1/query" --data-urlencode 'query=sum(http_requests_total)' \
    | json_check "d['data']['result'] and float(d['data']['result'][0]['value'][1]) > 0"
}

loki_has_api_logs() {
  curl -fsS -u "$grafana_auth" -G "${grafana_url}/api/datasources/proxy/uid/loki/loki/api/v1/query_range" \
    --data-urlencode 'query={service="api"} | json | message="request"' --data-urlencode 'limit=1' \
    | json_check "d['data']['result']"
}

grafana_has_dashboard() {
  curl -fsS -u "$grafana_auth" "${grafana_url}/api/dashboards/uid/securevault" \
    | json_check "len(d['dashboard']['panels']) > 0"
}

datasource_healthy() {
  curl -fsS -u "$grafana_auth" "${grafana_url}/api/datasources/uid/$1/health" | json_check "d['status']=='OK'"
}

# Algumas requisições para haver o que medir.
for _ in $(seq 1 5); do
  curl -fsS -o /dev/null "${api_url}/"
  curl -s -o /dev/null "${api_url}/nao-existe"
done

curl -fsS "${api_url}/metrics" | grep -q '^http_requests_total' && ok "API expõe métricas em /metrics"
eventually "Prometheus coleta a API" prometheus_target_up
eventually "Prometheus registrou as requisições" prometheus_has_requests
eventually "Grafana tem o dashboard do SecureVault" grafana_has_dashboard
eventually "fonte de dados Prometheus no Grafana" datasource_healthy prometheus
eventually "fonte de dados Loki no Grafana" datasource_healthy loki
eventually "logs JSON da API chegam ao Loki" loki_has_api_logs
