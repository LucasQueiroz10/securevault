#!/usr/bin/env bash
# Organiza o repositório no GitHub: configurações, labels, milestones, issues e
# Project board. Mantém essa organização versionada, como o resto da
# infraestrutura. Pode ser executado de novo: o que já existe é mantido.
#
# Requisitos: gh autenticado com acesso a projects
#   gh auth login
#   gh auth refresh -s project
#
# Uso: bash scripts/github-setup.sh
set -euo pipefail

repo="LucasQueiroz10/securevault"
owner="${repo%%/*}"
project_title="SecureVault"

say() { printf '\n== %s\n' "$1"; }

# --- Configurações do repositório -------------------------------------------
say "Configurações do repositório"
gh repo edit "$repo" \
  --description "Cofre de senhas com pipeline DevOps completo: CI/CD, DevSecOps e observabilidade (projeto da disciplina Integração DevOps, CEUB)" \
  --enable-issues \
  --enable-projects \
  --enable-wiki=false \
  --delete-branch-on-merge \
  --add-topic devops,devsecops,fastapi,python,postgresql,docker,docker-compose,github-actions,grafana,prometheus,password-manager
# Alertas do Dependabot e reporte privado de vulnerabilidades (SECURITY.md).
gh api -X PUT "repos/$repo/vulnerability-alerts" --silent
gh api -X PUT "repos/$repo/private-vulnerability-reporting" --silent
echo "ok"

# --- Labels -----------------------------------------------------------------
say "Labels"
label() { gh label create "$1" --repo "$repo" --color "$2" --description "$3" --force >/dev/null && echo "ok: $1"; }
label "type: feature"        "1d76db" "Nova funcionalidade"
label "type: bug"            "d73a4a" "Defeito"
label "type: devops"         "5319e7" "Pipeline, infraestrutura ou operação"
label "type: docs"           "0075ca" "Documentação"
label "role: dev"            "c2e0c6" "Papel de Desenvolvimento"
label "role: quality"        "fef2c0" "Papel de Qualidade"
label "role: ops"            "f9d0c4" "Papel de Operações/Infraestrutura"
label "area: app"            "bfdadc" "API, banco de dados ou interface"
label "area: ci-cd"          "bfdadc" "Workflows do GitHub Actions"
label "area: infra"          "bfdadc" "Docker, Compose, deploy"
label "area: security"       "bfdadc" "Segurança e DevSecOps"
label "area: observability"  "bfdadc" "Logs, métricas e dashboards"
label "priority: high"       "b60205" "Necessária para a próxima entrega"
label "dependencies"         "0366d6" "Atualização de dependências"
label "retroactive"          "ededed" "Registro de tarefa feita antes do uso de issues"

# --- Milestones ---------------------------------------------------------------
say "Milestones"
milestone() {
  local title="$1" due="$2" description="$3"
  if gh api "repos/$repo/milestones?state=all&per_page=100" --jq '.[].title' | grep -Fxq "$title"; then
    echo "já existe: $title"
  else
    gh api "repos/$repo/milestones" -f title="$title" -f due_on="${due}T23:59:59Z" \
      -f description="$description" --silent
    echo "criado: $title"
  fi
}
close_milestone() {
  local number
  number="$(gh api "repos/$repo/milestones?state=all&per_page=100" \
    --jq ".[] | select(.title == \"$1\") | .number")"
  gh api -X PATCH "repos/$repo/milestones/$number" -f state=closed --silent
}
milestone "A1" "2026-09-10" "Fase 1: Integração Contínua (CI) e conteinerização inicial"
milestone "A2" "2026-11-05" "Fase 2: Infraestrutura como Código (IaC) e Entrega Contínua (CD)"
milestone "A3" "2026-12-10" "Fase 3: pipeline completo, DevSecOps, observabilidade e apresentação final"

# --- Issues -------------------------------------------------------------------
say "Issues"
existing_issues="$(gh issue list --repo "$repo" --state all --limit 500 \
  --json number,title --jq '.[] | "\(.number)\t\(.title)"')"

# issue <título> <milestone> <labels> <corpo> [onde foi entregue]
# Com o último argumento (ex.: "PR #2" ou "commit abc1234"), a issue já foi
# entregue antes de existir: é um registro retroativo, que nasce fechado e
# aponta para o trabalho feito.
issue() {
  local title="$1" milestone="$2" labels="$3" body="$4" delivered="${5:-}" number url
  number="$(printf '%s\n' "$existing_issues" | awk -F'\t' -v t="$title" '$2 == t { print $1; exit }')"
  if [ -n "$number" ]; then
    echo "já existe: #$number $title"
  else
    if [ -n "$delivered" ]; then
      labels="$labels,retroactive"
      body="$body"$'\n\n'"> Registro retroativo: esta tarefa foi feita antes de o repositório usar issues. Entregue em: $delivered."
    fi
    url="$(gh issue create --repo "$repo" --title "$title" --milestone "$milestone" \
      --label "$labels" --body "$body")"
    number="${url##*/}"
    echo "criada: #$number $title"
    if [ -n "$delivered" ]; then
      gh issue close "$number" --repo "$repo" --reason completed \
        --comment "Entregue em: $delivered." >/dev/null
    fi
  fi
  created_issues+=("$number")
}
created_issues=()

# A1: entregue antes do uso de pull requests, em commits na main.
issue "build: estrutura inicial do repositório e proteção da main" "A1" \
  "type: devops,role: ops,area: ci-cd" \
  "Estrutura do projeto, estratégia trunk-based e ruleset de proteção da main." "commits c08409a e 18bc41b"
issue "feat: cadastro de usuário com testes automatizados" "A1" \
  "type: feature,role: dev,area: app" \
  "Modelos do banco e rota POST /auth/register com senha em Argon2id e testes com pytest." "commits ac514f0, 6c49b12 e 755f4fd"
issue "ci: pipeline de testes no GitHub Actions" "A1" \
  "type: devops,role: ops,area: ci-cd" \
  "Workflow que roda os testes a cada push e pull request na main." "commits f1750f9 e fac6040"

# A2
issue "feat: configuração por variáveis de ambiente" "A2" \
  "type: feature,role: dev,area: app" \
  "DATABASE_URL obrigatória, lida do ambiente, sem segredos no código." "PR #2"
issue "build: imagem Docker otimizada" "A2" \
  "type: devops,role: ops,area: infra" \
  "Dockerfile multi-stage, usuário sem privilégios, healthcheck e lint com hadolint." "PR #3"
issue "build: Docker Compose com PostgreSQL e migrações" "A2" \
  "type: devops,role: ops,area: infra" \
  "Stack local com PostgreSQL, migrações com Alembic e smoke test no CI." "PR #4"
issue "ci: publicação versionada da imagem no GHCR" "A2" \
  "type: devops,role: ops,area: ci-cd" \
  "Tags vX.Y.Z disparam o CD, que publica a imagem com versionamento semântico." "PR #5"
issue "ci: deploy automático em homologação simulada" "A2" \
  "type: devops,role: ops,area: ci-cd" \
  "Deploy da imagem publicada com verificação de versão e segredos do GitHub Actions." "PR #6"
issue "docs: simulação documentada de rollback" "A2" \
  "type: devops,role: ops,area: infra" \
  "Script e workflow de exercício de rollback, com evidências em docs/rollback.md." "PR #7"

# A3: já entregue
issue "feat: interface web de cadastro" "A3" \
  "type: feature,role: dev,area: app" \
  "Página web servida pela API para cadastro de usuários." "PR #8"

# A3: a fazer
issue "chore: organizar o repositório no GitHub" "A3" \
  "type: devops,role: quality,priority: high" \
  "Modelos de issue e PR, CONTRIBUTING, SECURITY, Dependabot, labels, milestones, Project board e verificação do título dos PRs.

- [ ] Modelos de issue e de pull request
- [ ] CONTRIBUTING.md e SECURITY.md
- [ ] Dependabot
- [ ] Labels, milestones e issues criados por script
- [ ] Project board" "PR #9"
issue "feat: login com token de acesso" "A3" \
  "type: feature,role: dev,area: app,priority: high" \
  "Rota de login que devolve um token de acesso com validade curta, exigido pelas rotas do cofre.

- [ ] POST /auth/login
- [ ] Rotas protegidas recusam requisições sem token válido
- [ ] Testes de sucesso, senha errada e token expirado" "PR #13"
issue "feat: cofre de credenciais cifrado" "A3" \
  "type: feature,role: dev,area: app,priority: high" \
  "Criar, listar, ver, editar e excluir credenciais. Os dados sensíveis são cifrados com AES-GCM e uma chave derivada da senha do usuário.

- [ ] CRUD em /credentials
- [ ] Dados cifrados no banco
- [ ] Um usuário não acessa credenciais de outro
- [ ] Testes" "PR #13"
issue "feat: categorias e log de auditoria" "A3" \
  "type: feature,role: dev,area: app" \
  "Organizar credenciais em categorias e registrar cada ação sobre elas.

- [ ] CRUD em /categories
- [ ] Ações registradas em audit_logs e listadas em /audit
- [ ] Testes" "PR #13"
issue "feat: interface web completa" "A3" \
  "type: feature,role: dev,area: app,priority: high" \
  "Login, logout, listagem, busca e edição das credenciais, categorias e histórico na interface web.

- [ ] Telas de login e do cofre
- [ ] Verificação da interface no CI" "PR #13"
issue "ci: análise estática de segurança (SAST) e de segredos" "A3" \
  "type: devops,role: quality,area: security,priority: high" \
  "Análise do código e busca de segredos a cada pull request, com resultados na aba Security.

- [ ] SAST no pipeline
- [ ] Busca de segredos no histórico
- [ ] Resultados em SARIF na aba Security" "PR #14"
issue "ci: varredura de vulnerabilidades em dependências e contêineres" "A3" \
  "type: devops,role: quality,area: security,priority: high" \
  "Varredura das dependências Python, da imagem Docker e dos arquivos de infraestrutura.

- [ ] Dependências
- [ ] Imagem Docker
- [ ] Dockerfile e Compose
- [ ] Vulnerabilidades altas ou críticas bloqueiam o pipeline" "PR #14"
issue "feat: instrumentar a API com métricas e logs estruturados" "A3" \
  "type: feature,role: ops,area: observability,priority: high" \
  "Métricas no formato do Prometheus em /metrics e logs em JSON.

- [ ] Latência, tráfego e erros por rota
- [ ] Logs em JSON sem dados sensíveis
- [ ] Testes" "PR #15"
issue "build: stack de observabilidade com Grafana" "A3" \
  "type: devops,role: ops,area: observability,priority: high" \
  "Prometheus, Loki e Grafana no Compose, com dashboard provisionado.

- [ ] Painéis de latência, taxa de erros, tráfego e consumo de recursos
- [ ] Painel de logs
- [ ] Sobe com docker compose" "PR #15"
issue "docs: arquitetura, diagrama do pipeline e análise de riscos" "A3" \
  "type: docs,role: quality,priority: high" \
  "README com arquitetura, diagrama do pipeline, execução local e relatório de riscos e post-mortem."
issue "docs: roteiro da apresentação e live demo" "A3" \
  "type: docs,role: ops,priority: high" \
  "Roteiro da demonstração: commit → testes/SAST → build/deploy → dashboard."
issue "chore: release v1.0.0" "A3" \
  "type: devops,role: ops,area: ci-cd,priority: high" \
  "Release final da A3, publicada pelo CD com o sistema completo."

close_milestone "A1"
close_milestone "A2"

# --- Títulos dos PRs antigos --------------------------------------------------
# PRs abertos antes do padrão de títulos recebem o título que teriam hoje. O
# histórico de commits não muda: só o título exibido no GitHub.
say "Títulos dos PRs antigos"
pr_title() {
  if [ "$(gh pr view "$1" --repo "$repo" --json title --jq .title)" != "$2" ]; then
    gh pr edit "$1" --repo "$repo" --title "$2" >/dev/null
    echo "ajustado: #$1 $2"
  else
    echo "já está no padrão: #$1"
  fi
}
pr_title 1 "docs: save README as UTF-8"
pr_title 3 "build: add optimized Docker image"
pr_title 4 "build: add Docker Compose stack with PostgreSQL"
pr_title 5 "ci: publish versioned images to GHCR"
pr_title 6 "ci: deploy published image to simulated environment"
pr_title 7 "docs: add rollback drill and documentation"
pr_title 8 "feat: add web registration interface"

# --- Checks obrigatórios na main ---------------------------------------------
# O ruleset "main" exige PR e impede exclusão e push forçado. Aqui ficam os checks
# que precisam passar antes do merge: CI, título do PR e segurança.
say "Checks obrigatórios na main"
required_checks="test docker conventional-title sast secrets dependencies container"
ruleset_id="$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name == "main") | .id')"
gh api "repos/$repo/rulesets/$ruleset_id" \
  | REQUIRED="$required_checks" "${PYTHON:-python}" -c '
import json, os, sys
ruleset = json.load(sys.stdin)
# integration_id 15368: o app do GitHub Actions, que publica esses checks.
checks = [{"context": name, "integration_id": 15368} for name in os.environ["REQUIRED"].split()]
for rule in ruleset["rules"]:
    if rule["type"] == "required_status_checks":
        rule["parameters"]["required_status_checks"] = checks
print(json.dumps({"rules": ruleset["rules"]}))
' \
  | gh api -X PUT "repos/$repo/rulesets/$ruleset_id" --input - \
      --jq '"exigidos: " + ([.rules[] | select(.type == "required_status_checks") | .parameters.required_status_checks[].context] | join(", "))'

# --- Project board ------------------------------------------------------------
say "Project board"
project_number="$(gh project list --owner "$owner" --format json \
  --jq ".projects[] | select(.title == \"$project_title\") | .number")"
if [ -z "$project_number" ]; then
  project_number="$(gh project create --owner "$owner" --title "$project_title" \
    --format json --jq '.number')"
  echo "criado: projeto #$project_number"
else
  echo "já existe: projeto #$project_number"
fi
gh project link "$project_number" --owner "$owner" --repo "$repo" >/dev/null 2>&1 || true

for number in "${created_issues[@]}"; do
  gh project item-add "$project_number" --owner "$owner" \
    --url "https://github.com/$repo/issues/$number" >/dev/null
done
echo "ok: ${#created_issues[@]} issues no projeto"

say "Pronto"
echo "Issues:    https://github.com/$repo/issues"
echo "Milestones: https://github.com/$repo/milestones?state=all"
echo "Projeto:   https://github.com/users/$owner/projects/$project_number"
