#!/usr/bin/env bash
# Teste ponta a ponta do cofre contra a stack do Docker Compose (PostgreSQL de
# verdade): cadastro, login, categoria, credencial, auditoria e logout. Também
# confere direto no banco que a senha guardada está cifrada.
#
# Uso: bash scripts/vault-e2e.sh [url-base]
# Fica fora do smoke test: o smoke test também roda em rollbacks para versões
# anteriores ao cofre, que não têm essas rotas.
set -euo pipefail

base_url="${1:-http://127.0.0.1:8000}"
python_bin="${PYTHON:-python3}"
username="e2e_$(date +%s)_${RANDOM}"
master_password="$(openssl rand -hex 16)"
secret="e2e-secret-$(openssl rand -hex 12)"
token=""

fail() { echo "FALHOU: $1"; exit 1; }
ok() { echo "OK: $1"; }

# request <método> <rota> [corpo JSON] -> grava o corpo em $body e o status em $status
request() {
  local args=(-s -o /tmp/e2e-body -w '%{http_code}' -X "$1" "${base_url}$2")
  [ -n "${3:-}" ] && args+=(-H 'Content-Type: application/json' -d "$3")
  [ -n "$token" ] && args+=(-H "Authorization: Bearer ${token}")
  status="$(curl "${args[@]}")"
  body="$(cat /tmp/e2e-body)"
}

expect() {
  [ "$status" = "$2" ] || fail "$1 (esperado $2, recebido $status: $body)"
  ok "$1"
}

json() { printf '%s' "$body" | "$python_bin" -c "import json,sys; print(json.load(sys.stdin)$1)"; }

request POST /auth/register "{\"username\":\"${username}\",\"password\":\"${master_password}\"}"
expect "cadastro" 201

request POST /auth/login "{\"username\":\"${username}\",\"password\":\"wrong-password\"}"
expect "login com senha errada é recusado" 401

request POST /auth/login "{\"username\":\"${username}\",\"password\":\"${master_password}\"}"
expect "login" 200
token="$(json "['access_token']")"

request POST /categories '{"name":"E2E"}'
expect "criar categoria" 201
category_id="$(json "['id']")"

request POST /credentials "{\"title\":\"E2E GitHub\",\"username\":\"e2e\",\"password\":\"${secret}\",\"category_id\":\"${category_id}\"}"
expect "criar credencial" 201
credential_id="$(json "['id']")"

request GET "/credentials?q=github"
expect "buscar credencial" 200
[ "$(json "[0]['id']")" = "$credential_id" ] || fail "a busca não encontrou a credencial"

request GET "/credentials/${credential_id}"
expect "abrir credencial" 200
[ "$(json "['password']")" = "$secret" ] || fail "a senha decifrada não confere"
ok "senha decifrada confere"

# Direto no banco: a senha não pode aparecer em texto puro em lugar nenhum.
# O título, que é guardado em texto puro, serve de controle: se ele não aparece,
# o dump falhou e a ausência da senha não provaria nada.
dump="$(docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only')"
grep -q "E2E GitHub" <<< "$dump" || fail "o dump do banco não trouxe a credencial criada"
if grep -q "$secret" <<< "$dump"; then
  fail "a senha aparece em texto puro no banco"
fi
ok "a senha está cifrada no banco"

request GET /audit
expect "histórico" 200
[ "$(json "[0]['action']")" = "viewed" ] || fail "a última ação registrada deveria ser 'viewed'"
ok "histórico registra as ações"

request DELETE "/credentials/${credential_id}"
expect "excluir credencial" 204

request POST /auth/logout
expect "logout" 204

request GET /credentials
expect "token recusado depois do logout" 401
