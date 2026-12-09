#!/usr/bin/env bash
# Gera tráfego realista na API para alimentar o dashboard do Grafana na
# demonstração: logins (aceitos e recusados), uso do cofre, erros 404 e uma
# rajada de senhas erradas que dispara o bloqueio de login.
#
# Uso: bash scripts/demo-traffic.sh [url-base] [rodadas]
# Cria um usuário descartável. Não use contra um ambiente com dados reais.
set -euo pipefail

base_url="${1:-http://127.0.0.1:8000}"
rounds="${2:-30}"
python_bin="${PYTHON:-python3}"
username="demo_$(date +%s)_${RANDOM}"
password="$(openssl rand -hex 16)"

call() {
  # call <método> <rota> [corpo] [token] -> imprime o corpo da resposta
  local args=(-s -X "$1" "${base_url}$2" -H "X-Request-ID: demo-${RANDOM}${RANDOM}")
  [ -n "${3:-}" ] && args+=(-H 'Content-Type: application/json' -d "$3")
  [ -n "${4:-}" ] && args+=(-H "Authorization: Bearer $4")
  curl "${args[@]}"
}

field() { "$python_bin" -c "import json,sys; print(json.load(sys.stdin)$1)"; }

echo "Usuário de demonstração: ${username}"
call POST /auth/register "{\"username\":\"${username}\",\"password\":\"${password}\"}" > /dev/null
token="$(call POST /auth/login "{\"username\":\"${username}\",\"password\":\"${password}\"}" | field "['access_token']")"

category_id="$(call POST /categories '{"name":"Demo"}' "$token" | field "['id']")"

ids=()
for name in GitHub Banco E-mail Faculdade Streaming; do
  ids+=("$(call POST /credentials "{\"title\":\"${name}\",\"password\":\"$(openssl rand -hex 12)\",\"category_id\":\"${category_id}\"}" "$token" | field "['id']")")
done

for ((i = 1; i <= rounds; i++)); do
  call GET / > /dev/null
  call GET /credentials "" "$token" > /dev/null
  call GET "/credentials?q=git" "" "$token" > /dev/null
  id="${ids[$((RANDOM % ${#ids[@]}))]}"
  call GET "/credentials/${id}" "" "$token" > /dev/null
  call POST "/credentials/${id}/copied" "" "$token" > /dev/null
  call GET /audit "" "$token" > /dev/null

  # Erros de cliente: rota inexistente, credencial inexistente e acesso sem sessão.
  call GET /nao-existe > /dev/null
  call GET "/credentials/00000000-0000-0000-0000-000000000000" "" "$token" > /dev/null
  call GET /credentials > /dev/null

  # De vez em quando, alguém erra a senha.
  if ((i % 5 == 0)); then
    call POST /auth/login "{\"username\":\"${username}\",\"password\":\"senha-errada\"}" > /dev/null
  fi
  printf '.'
done
echo

# Rajada de senhas erradas contra outra conta: aparece no painel de logins
# recusados, dispara o bloqueio (429) depois de 5 tentativas e o alerta
# LoginBruteForce do Prometheus.
victim="alvo_$(date +%s)"
call POST /auth/register "{\"username\":\"${victim}\",\"password\":\"$(openssl rand -hex 16)\"}" > /dev/null
for _ in $(seq 1 20); do
  call POST /auth/login "{\"username\":\"${victim}\",\"password\":\"chute-$RANDOM\"}" > /dev/null
done

call POST /auth/logout "" "$token" > /dev/null
echo "Pronto: ${rounds} rodadas e uma tentativa de força bruta contra ${victim}."
