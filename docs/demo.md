# Roteiro da apresentação e da demonstração ao vivo

Roteiro da apresentação final da A3. A demonstração percorre o fluxo pedido no enunciado: **commit → testes/SAST → build/deploy → dados no dashboard**.

Tempo estimado: 15 a 20 minutos. O CI leva cerca de 6 minutos e o CD cerca de 8, então a apresentação dos outros itens acontece enquanto os pipelines rodam.

## Antes da apresentação

Faça estes passos com pelo menos uma hora de antecedência.

1. **Stack local com observabilidade, na versão publicada mais recente.** No PowerShell, na raiz do repositório:

   ```powershell
   git switch main
   git pull
   $env:API_IMAGE = "ghcr.io/lucasqueiroz10/securevault-api:1.0.0"
   docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --no-build --wait
   Remove-Item Env:API_IMAGE
   ```

   O `.env` da raiz precisa ter `GRAFANA_ADMIN_PASSWORD`.

2. **Dados no dashboard.** Rode o gerador de tráfego e confira a stack:

   ```bash
   bash scripts/demo-traffic.sh
   bash scripts/observability-check.sh
   ```

3. **Abas abertas no navegador**, nesta ordem:

   | Aba | Endereço |
   |---|---|
   | Repositório | <https://github.com/LucasQueiroz10/securevault> |
   | Issues e milestones | <https://github.com/LucasQueiroz10/securevault/milestones?state=all> |
   | Actions | <https://github.com/LucasQueiroz10/securevault/actions> |
   | Security | <https://github.com/LucasQueiroz10/securevault/security> |
   | Releases | <https://github.com/LucasQueiroz10/securevault/releases> |
   | Aplicação | <http://127.0.0.1:8000> |
   | Grafana | <http://127.0.0.1:3000> |
   | Alertas do Prometheus | <http://127.0.0.1:9090/alerts> |

4. **Plano B.** Deixe aberta a execução completa mais recente do CI e do CD na aba Actions. Se a internet ou o GitHub falharem, a demonstração continua com essas execuções e com a stack local.

## Roteiro

### 1. Contexto (2 min)

- O SecureVault é um cofre de senhas: cada credencial é cifrada com AES-256-GCM, usando uma chave derivada da senha mestra, que nunca é gravada.
- Projeto individual: Desenvolvimento, Qualidade e Operações ficam com a mesma pessoa. As labels `role:` mostram qual papel cada tarefa exerceu.
- Mostre o diagrama de [arquitetura](../README.md#arquitetura) no README.

### 2. Organização do repositório (2 min)

- **Milestones:** A1, A2 e A3, com as datas de entrega e o progresso.
- **Issues:** cada tarefa com labels de tipo, papel e área. As tarefas feitas antes do uso de issues aparecem com a label `retroactive` e apontam para os commits e PRs.
- **Pull requests:** títulos no padrão `tipo: descrição` e `Closes #N`.
- **Ruleset da `main`:** sete checks obrigatórios (Settings → Rules).
- **Histórico de commits:** `git log --oneline --graph` mostra o trunk-based com branches curtas.

### 3. A mudança ao vivo (1 min)

Uma mudança pequena e visível: aumentar a senha gerada pela interface de 20 para 24 caracteres.

```bash
git switch -c feat/longer-generated-password
```

Em `backend/app/static/app.js`, troque `function generatePassword(length = 20)` por `function generatePassword(length = 24)`. Depois:

```bash
git add backend/app/static/app.js
git commit -m "feat: generate 24-character passwords"
git push -u origin feat/longer-generated-password
gh pr create --fill --title "feat: generate 24-character passwords" --body "Closes #<número da issue>"
```

Se quiser uma issue para a mudança, crie antes com `gh issue create --title "feat: senha gerada com 24 caracteres" --label "type: feature" --milestone A3`.

### 4. Testes e SAST no pull request (6 min, enquanto o pipeline roda)

Na aba do PR, mostre os checks rodando e explique cada um:

| Check | O que mostrar |
|---|---|
| `test` | 65 testes, incluindo a prova de que a senha não aparece nos logs |
| `docker` | hadolint, imagem, migrações, smoke test, e2e (com o `pg_dump` sem a senha) e observabilidade |
| `sast`, `codeql` | Análise do código; resultados na aba Security |
| `secrets` | Gitleaks em todo o histórico |
| `dependencies`, `container` | Vulnerabilidades em pacotes e na imagem; o gate só bloqueia o que tem correção |
| `conventional-title` | Título do PR no padrão |

Enquanto espera, mostre a aba **Security** com os resultados em SARIF e o [Pipeline DevSecOps](../README.md#pipeline-devsecops) no README.

Com todos os checks verdes, faça o merge.

### 5. Build e deploy (8 min, enquanto o CD roda)

Crie a release a partir da `main` atualizada:

```bash
git switch main
git pull
git tag -a v1.0.1 -m "Senha gerada com 24 caracteres"
git push origin v1.0.1
```

Na aba Actions, acompanhe o CD: `ci` e `security` → `publish` (imagem no GHCR) → `deploy` (homologação simulada, com smoke test) → `release`.

Enquanto o CD roda, mostre:

- a seção [Segurança do cofre](../README.md#segurança-do-cofre) e o cofre funcionando em <http://127.0.0.1:8000>;
- a [análise de riscos](../README.md#análise-de-riscos) e o [post-mortem](../README.md#post-mortem-dependência-ausente-na-imagem);
- o [procedimento de rollback](rollback.md).

Quando a release aparecer, implante a nova versão na stack local:

```bash
bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:1.0.1 1.0.1
```

O deploy pede um novo login no cofre: as sessões ficam na memória da API e são descartadas quando ela reinicia.

### 6. Dados no dashboard (3 min)

```bash
bash scripts/demo-traffic.sh
```

No Grafana:

1. **Versão** mudou para `1.0.1`: o deploy aparece no dashboard.
2. **Tráfego, taxa de erros e latência**: os sinais de ouro. Mostre o p95 por rota e por que o login é mais lento (Argon2).
3. **Consumo de recursos**: CPU e memória do processo da API.
4. **Logins por resultado** e **Logins recusados**: a tentativa de força bruta do script.
5. **Alertas**: `LoginBruteForce` disparando. Confirme em <http://127.0.0.1:9090/alerts>.
6. **Logs da API**: abra uma linha, copie o `request_id` e filtre em Explore com `{service="api"} | json | request_id="<id>"`.

Na interface, gere uma senha nova: ela tem 24 caracteres, a mudança feita no início.

### 7. Fechamento (1 min)

- Recapitule o fluxo: issue → branch → PR com checks obrigatórios → merge → tag → CD → dashboard.
- Mostre o [roteiro DevOps](../README.md#roteiro-devops) com todas as entregas concluídas.
- Cite os próximos passos da análise de riscos: backup do banco, HTTPS e notificação de alertas.

## Se algo der errado

| Problema | O que fazer |
|---|---|
| Um check falha no PR | Abra o log do job e mostre a falha: é o pipeline funcionando. Corrija em um novo commit |
| O CD demora | Siga para a seção 6 com a versão atual e mostre a execução anterior do CD |
| O deploy local falha | `docker compose logs api`; para voltar, use `bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:1.0.0 1.0.0` |
| O dashboard está vazio | `bash scripts/demo-traffic.sh` e aguarde 30 segundos (coleta a cada 15 s) |
| Sem internet | Stack local e execuções anteriores já abertas na aba Actions |
