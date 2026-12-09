# Como reproduzir o fluxo completo

Este guia percorre, passo a passo, o fluxo pedido na A3: **commit → testes/SAST → build/deploy → dados no dashboard**. Ele permite verificar cada etapa com uma mudança real, sem depender de uma apresentação.

O CI leva cerca de 6 minutos e o CD cerca de 8.

## Pré-requisitos

- Docker em execução e o `gh` autenticado com permissão de escrita no repositório.
- O `.env` da raiz criado a partir do [.env.example](../.env.example), com `POSTGRES_*` e `GRAFANA_ADMIN_PASSWORD` definidos.

## 1. Subir a versão publicada com a observabilidade

Na raiz do repositório, com a imagem publicada da versão atual (PowerShell):

```powershell
git switch main
git pull
$env:API_IMAGE = "ghcr.io/lucasqueiroz10/securevault-api:1.0.0"
docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --no-build --wait
Remove-Item Env:API_IMAGE
```

Gere dados e confira que a telemetria está chegando:

```bash
bash scripts/demo-traffic.sh
bash scripts/observability-check.sh
```

| Serviço | Endereço |
|---|---|
| Aplicação | <http://127.0.0.1:8000> |
| Grafana | <http://127.0.0.1:3000> (usuário `admin`) |
| Prometheus | <http://127.0.0.1:9090> |

No Grafana, o painel **Versão** mostra `1.0.0`.

## 2. Fazer uma mudança (commit)

Uma mudança pequena e visível: aumentar a senha gerada pela interface de 20 para 24 caracteres. Primeiro, a issue e a branch:

```bash
gh issue create --title "feat: senha gerada com 24 caracteres" --label "type: feature,role: dev,area: app" --milestone A3 --body "A senha gerada pela interface passa de 20 para 24 caracteres."
git switch -c feat/longer-generated-password
```

Em `backend/app/static/app.js`, troque `function generatePassword(length = 20)` por `function generatePassword(length = 24)`. Depois:

```bash
git add backend/app/static/app.js
git commit -m "feat: generate 24-character passwords"
git push -u origin feat/longer-generated-password
gh pr create --title "feat: generate 24-character passwords" --body "Closes #<número da issue>"
```

## 3. Testes e SAST no pull request

O PR dispara os workflows de CI, de segurança e do título. O ruleset da `main` só libera o merge com os sete checks obrigatórios verdes:

| Check | O que verifica |
|---|---|
| `test` | 65 testes, incluindo a prova de que a senha não aparece nos logs |
| `docker` | hadolint, imagem, migrações, smoke test, e2e do cofre (com o `pg_dump` sem a senha) e observabilidade |
| `sast` | Bandit no código Python |
| `secrets` | Gitleaks em todo o histórico |
| `dependencies` | pip-audit e Trivy nas dependências |
| `container` | Trivy no Dockerfile e na imagem; só bloqueia o que tem correção |
| `conventional-title` | Título do PR no padrão `tipo: descrição` |

O CodeQL também roda e publica os alertas no PR e na aba **Security**, sem bloquear o merge. Acompanhe com `gh pr checks --watch` e, com tudo verde, faça o merge.

## 4. Build e deploy

Crie a versão a partir da `main` atualizada:

```bash
git switch main
git pull
git tag -a v1.0.1 -m "Senha gerada com 24 caracteres"
git push origin v1.0.1
```

O CD roda `ci` e `security` → `publish` (imagem no GHCR) → `deploy` (homologação simulada, com smoke test) → `release`. Acompanhe com `gh run watch`.

Quando a release aparecer, implante a nova versão na stack local:

```bash
bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:1.0.1 1.0.1
```

O deploy pede um novo login no cofre, porque as sessões ficam na memória da API e são descartadas quando ela reinicia.

## 5. Dados no dashboard

```bash
bash scripts/demo-traffic.sh
```

No Grafana, confira:

1. **Versão**: passou para `1.0.1`, ou seja, o deploy aparece no dashboard.
2. **Tráfego, taxa de erros e latência**: os sinais de ouro, incluindo o p95 por rota. O login é mais lento por causa do Argon2.
3. **Consumo de recursos**: CPU, memória e descritores de arquivo do processo da API.
4. **Logins por resultado** e **Logins recusados**: a tentativa de força bruta do script.
5. **Alertas**: `LoginBruteForce` disparando, também em <http://127.0.0.1:9090/alerts>.
6. **Logs da API**: abra uma linha, copie o `request_id` e filtre em Explore com `{service="api"} | json | request_id="<id>"`.

Na interface, gere uma senha nova: ela tem 24 caracteres.

## Se algo der errado

| Problema | O que fazer |
|---|---|
| Um check falha no PR | Abra o log do job, corrija e envie um novo commit |
| O deploy local falha | Veja `docker compose logs api`. Para voltar, use `bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:1.0.0 1.0.0` |
| O dashboard está vazio | Rode `bash scripts/demo-traffic.sh` e aguarde 30 segundos (a coleta é a cada 15 s) |
| Portas 3000, 8000 ou 9090 ocupadas | Outra stack está no ar. Veja com `docker ps` e pare a que não é necessária |
