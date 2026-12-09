# SecureVault

Cofre de senhas com API e interface web. Cada credencial é cifrada com AES-256-GCM, usando uma chave derivada da senha mestra do usuário. Foi desenvolvido como projeto de aprendizado prático de desenvolvimento de software e DevOps, na disciplina Integração DevOps do CEUB. Está prevista uma interface desktop para substituir a web.

**Situação:** sistema completo, com pipeline de CI/CD, DevSecOps e observabilidade. A versão atual está em [Releases](https://github.com/LucasQueiroz10/securevault/releases), e as mudanças de cada versão estão no [CHANGELOG](CHANGELOG.md).

## Sumário

- [Arquitetura](#arquitetura) e [pipeline completo](#pipeline-completo)
- [Como executar](#como-executar) e [configuração](#configuração)
- [API](#api), [segurança do cofre](#segurança-do-cofre) e [interface web](#interface-web)
- [Observabilidade](#observabilidade): métricas, logs, dashboard e alertas
- Pipelines: [CI](#pipeline-de-ci), [DevSecOps](#pipeline-devsecops) e [CD](#pipeline-de-cd)
- [Versionamento](#versionamento) e [rollback](#rollback)
- [Organização do trabalho](#organização-do-trabalho)
- [Análise de riscos](#análise-de-riscos) e [post-mortem](#post-mortem-dependência-ausente-na-imagem)
- [Limitações conhecidas](#limitações-conhecidas) e [roteiro DevOps](#roteiro-devops)
- Documentos: [práticas de DevOps](devops.md), [contribuição](CONTRIBUTING.md), [segurança](SECURITY.md), [rollback](docs/rollback.md) e [como reproduzir o fluxo completo](docs/fluxo-completo.md)

## Arquitetura

```mermaid
flowchart TB
    subgraph Cliente
        B[Navegador<br/>HTML, CSS e JavaScript]
    end

    subgraph Principal[Stack principal: docker-compose.yml]
        API[API FastAPI<br/>Uvicorn, usuário sem privilégios]
        M[migrate<br/>Alembic, roda e termina]
        DB[(PostgreSQL 17<br/>volume db-data)]
    end

    subgraph Obs[Observabilidade: docker-compose.observability.yml]
        P[Prometheus<br/>métricas e alertas]
        A[Grafana Alloy<br/>coleta de logs]
        L[Loki<br/>logs]
        G[Grafana<br/>dashboard]
    end

    B -- "HTTP em 127.0.0.1:8000<br/>token Bearer" --> API
    API -- SQLAlchemy --> DB
    M -- migrações --> DB
    P -- "GET /metrics" --> API
    A -- "logs JSON dos contêineres" --> L
    G --> P
    G --> L
```

Dentro da API, cada requisição passa por camadas com responsabilidades separadas:

| Camada | Pasta | Responsabilidade |
|---|---|---|
| Rotas | `backend/app/api/routes` | HTTP: validação da entrada, códigos de status e autenticação (`deps.py`) |
| Serviços | `backend/app/services` | Regras de negócio: login, bloqueio, criptografia das credenciais e histórico |
| Repositórios | `backend/app/repositories` | Consultas ao banco, sempre filtradas pelo dono dos dados |
| Modelos | `backend/app/models` | Tabelas do banco (SQLAlchemy) |
| Núcleo | `backend/app/core` | Configuração, criptografia, sessões e observabilidade |

A interface web é servida pela própria API e só usa os endpoints públicos. Por isso, ela pode ser trocada por um cliente desktop sem mudar a API.

## Pipeline completo

Do commit ao dashboard:

```mermaid
flowchart LR
    C[Commit em branch curta] --> PR[Pull request]

    subgraph CI[CI: ci.yml]
        T[test<br/>pytest] --> D[docker<br/>hadolint, imagem, migrações,<br/>smoke, e2e e observabilidade]
    end

    subgraph SEC[Security: security.yml]
        S1[sast<br/>Bandit]
        S2[codeql]
        S3[secrets<br/>Gitleaks]
        S4[dependencies<br/>pip-audit e Trivy]
        S5[container<br/>Trivy]
    end

    PR --> CI
    PR --> SEC
    PR --> TT[conventional-title]
    CI --> R{Ruleset da main:<br/>checks obrigatórios}
    SEC --> R
    TT --> R
    R -- merge --> MAIN[main]
    MAIN -- "tag vX.Y.Z" --> CD

    subgraph CD[CD: cd.yml]
        direction TB
        C1[ci + security] --> PUB[publish<br/>imagem no GHCR]
        PUB --> DEP[deploy<br/>homologação simulada]
        DEP --> REL[release<br/>GitHub Release]
    end

    DEP --> DASH[Grafana:<br/>versão nova no dashboard]
```

| Etapa | Onde | O que garante |
|---|---|---|
| Commit e PR | [CONTRIBUTING.md](CONTRIBUTING.md) | Branch curta, padrão de commits e issue ligada ao PR |
| Testes | job `test` | 65 testes de API, criptografia, sessões, permissões e telemetria |
| Build e integração | job `docker` | Imagem válida, migrações corretas, fluxo do cofre no PostgreSQL e telemetria chegando ao Grafana |
| Segurança | [security.yml](.github/workflows/security.yml) | Código, segredos, dependências e imagem sem problemas graves corrigíveis |
| Merge | ruleset da `main` | Nada entra sem PR e sem os sete checks obrigatórios |
| Publicação | job `publish` | Imagem versionada no GHCR, só a partir da `main` |
| Deploy | job `deploy` | A imagem publicada sobe, migra o banco e passa no smoke test |
| Release | job `release` | Release no GitHub com o digest da imagem |
| Operação | Grafana e Prometheus | Tráfego, erros, latência, recursos e alertas da versão em execução |

## Projeto individual

Este projeto é desenvolvido por uma única pessoa, Lucas Queiroz Costa, com o conhecimento do professor da disciplina. As três funções sugeridas para os grupos ficam com o autor:

| Função | Responsabilidades no projeto |
|---|---|
| Desenvolvimento | API, interface web, banco de dados e migrações |
| Qualidade | Testes automatizados, smoke test e exercício de rollback |
| Operações/Infraestrutura | Docker, Docker Compose, pipelines de CI/CD, segredos e versões |

## Stack

| Camada | Tecnologia | Situação |
|---|---|---|
| Interface web | HTML, CSS e JavaScript, sem framework, servidos pela API | Em uso |
| Interface desktop | Python + PySide6 | Planejada, para substituir a interface web |
| Backend | Python 3.12 + FastAPI + Uvicorn | Em desenvolvimento |
| Banco de dados | PostgreSQL 17 | Em uso no Docker Compose; o desenvolvimento sem Docker pode usar SQLite |
| Acesso ao banco | SQLAlchemy + psycopg | Em uso |
| Migrações | Alembic | Em uso |
| Hash de senhas e derivação da chave | Argon2id (`argon2-cffi`) | Em uso |
| Criptografia das credenciais | AES-256-GCM (`cryptography`) | Em uso |
| Testes | pytest + httpx | Em uso |
| Contêiner | Docker (imagem multi-stage) | Em uso |
| Orquestração local | Docker Compose | Em uso |
| Lint do Dockerfile | hadolint | Em uso |
| CI | GitHub Actions | Em uso |
| CD | GitHub Actions, com publicação no GitHub Container Registry (GHCR) e deploy em ambiente simulado | Em uso |
| Segredos do pipeline | GitHub Secrets (environment `homologacao`) | Em uso |
| SAST | Bandit e CodeQL | Em uso |
| Busca de segredos | Gitleaks | Em uso |
| Vulnerabilidades em dependências | pip-audit e Trivy | Em uso |
| Vulnerabilidades na imagem e no Dockerfile | Trivy | Em uso |
| Métricas | `prometheus_client` na API e Prometheus 3 | Em uso |
| Logs | JSON na saída padrão, Grafana Alloy e Loki 3 | Em uso |
| Dashboards e alertas | Grafana 13 e regras de alerta do Prometheus | Em uso |
| Atualização de dependências | Dependabot | Em uso |
| Organização do trabalho | GitHub Issues, Milestones e Projects | Em uso |

## Estrutura do repositório

```text
.github/workflows/ci.yml   Pipeline de integração contínua
.github/workflows/pr-title.yml   Recusa PRs com título fora do padrão de commits
.github/workflows/security.yml   Pipeline DevSecOps: SAST, segredos, dependências e imagem
.github/ISSUE_TEMPLATE/    Modelos de issue (funcionalidade, defeito, DevOps)
.github/pull_request_template.md   Modelo de PR com o checklist de revisão
.github/dependabot.yml     Atualização semanal de dependências
.github/CODEOWNERS         Responsável por revisar cada parte
CONTRIBUTING.md            Fluxo de trabalho, branches, commits e labels
SECURITY.md                Como reportar vulnerabilidades
scripts/github-setup.sh    Cria labels, milestones, issues e o Project board
.github/workflows/cd.yml   Pipeline de entrega: publica, implanta e cria a release
.github/workflows/rollback-drill.yml   Exercício de rollback, iniciado à mão
docs/rollback.md           Procedimento de rollback e evidências da simulação
docs/fluxo-completo.md     Passo a passo para reproduzir o fluxo commit → pipeline → deploy → dashboard
CHANGELOG.md               Mudanças de cada versão
docker-compose.yml         Sobe a API, as migrações e o PostgreSQL
docker-compose.observability.yml   Prometheus, Loki, Alloy e Grafana
observability/             Configuração da observabilidade (coleta, alertas e dashboard)
.env.example               Modelo das variáveis do Compose (só valores fictícios)
scripts/deploy.sh          Implanta uma versão publicada e roda o smoke test
scripts/rollback-drill.sh  Simula uma versão com defeito e o rollback
scripts/smoke-test.sh      Verifica a API, a versão no ar e a gravação no banco
scripts/vault-e2e.sh       Testa o fluxo completo do cofre e confere que o banco só guarda dados cifrados
scripts/observability-check.sh   Confere que métricas e logs chegam ao Prometheus, ao Loki e ao Grafana
scripts/demo-traffic.sh    Gera tráfego e uma tentativa de força bruta para alimentar o dashboard
devops.md                  Práticas de DevOps usadas no projeto
backend/
  app/                     Código da API (rotas, serviços, repositórios, modelos)
  app/core/security.py     Hash de senhas, derivação da chave e criptografia
  app/core/sessions.py     Sessões de login e bloqueio por tentativas
  app/core/observability.py   Métricas, logs em JSON e id das requisições
  app/static/              Interface web (HTML, CSS e JavaScript)
  migrations/              Histórico de alterações do banco (Alembic)
  tests/                   Testes automatizados
  Dockerfile               Receita da imagem da API
  .dockerignore            Define o que pode entrar na imagem
  .env.example             Modelo das variáveis do backend sem Docker (só valores fictícios)
  requirements.txt         Dependências de produção
  requirements-dev.txt     Dependências de produção + testes
```

## Como executar

### Com Docker Compose (recomendado)

Requer o Docker em execução. Crie o `.env` na raiz do repositório e troque a senha:

```powershell
Copy-Item .env.example .env
```

Depois, suba tudo:

```powershell
docker compose up -d --build --wait
```

O Compose inicia os serviços nesta ordem:

1. **`db`:** o PostgreSQL. Os próximos serviços esperam o banco ficar saudável.
2. **`migrate`:** aplica as migrações e termina.
3. **`api`:** a API, em <http://127.0.0.1:8000/docs>.

Para conferir e administrar a stack:

| Comando | O que faz |
|---|---|
| `bash scripts/smoke-test.sh` | Testa a API e a gravação no banco (cria um usuário descartável) |
| `docker compose ps -a` | Mostra a situação dos serviços (`migrate` aparece como encerrado) |
| `docker compose logs -f api` | Acompanha os logs da API |
| `docker compose down` | Para a stack e mantém os dados |
| `docker compose down -v` | Para a stack e **apaga os dados do banco** |

Para subir também a observabilidade (Prometheus, Loki, Alloy e Grafana), veja [Observabilidade](#observabilidade).

### Com uma versão publicada

Para rodar uma release do registry em vez de gerar a imagem localmente, informe a versão em `API_IMAGE`:

```powershell
$env:API_IMAGE = "ghcr.io/lucasqueiroz10/securevault-api:0.1.1"
docker compose up -d --no-build --wait
```

Trocar a versão preserva os dados do banco. Para voltar a usar a imagem local, rode `Remove-Item Env:API_IMAGE`.

### Sem Docker

Usa SQLite por padrão, o que basta para desenvolver a API:

```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload
```

### Testes

```powershell
cd backend
pytest
```

Os testes usam um SQLite em memória, então não precisam de um banco instalado. A aplicação ainda exige a `DATABASE_URL` para iniciar, por isso é preciso ter o `backend/.env` ou essa variável definida.

## Configuração

Os arquivos `.env` ficam fora do Git. Nunca coloque credenciais reais nos arquivos `.env.example`, no código, no `Dockerfile`, no `docker-compose.yml` ou neste README.

### Docker Compose (`.env` na raiz)

| Variável | Obrigatória | Descrição |
|---|---|---|
| `POSTGRES_USER` | Sim | Usuário do banco |
| `POSTGRES_PASSWORD` | Sim | Senha do banco. Use só letras e números, porque ela também entra na URL de conexão |
| `POSTGRES_DB` | Sim | Nome do banco |
| `API_IMAGE` | Não | Imagem da API a executar. O padrão é `securevault-api:local` |
| `APP_VERSION` | Não | Versão informada em `/health`. É gravada na imagem durante a release, e o padrão é `dev` |
| `GRAFANA_ADMIN_PASSWORD` | Só com a observabilidade | Senha do usuário `admin` do Grafana |

Sem as variáveis obrigatórias, o Compose para com um erro antes de iniciar qualquer serviço. A senha do banco só é definida quando o volume é criado pela primeira vez: para trocá-la depois, é preciso alterá-la dentro do PostgreSQL ou recriar o volume, o que apaga os dados.

### Backend sem Docker (`backend/.env`)

| Variável | Obrigatória | Descrição |
|---|---|---|
| `DATABASE_URL` | Sim | URL de conexão com o banco, no formato do SQLAlchemy |

Sem essa variável, a aplicação não inicia. Para PostgreSQL, a URL precisa indicar o driver: `postgresql+psycopg://usuario:senha@host:5432/banco`.

### Opcionais (com valor padrão)

| Variável | Padrão | Descrição |
|---|---|---|
| `SESSION_TTL_MINUTES` | `30` | Duração de uma sessão de login |
| `LOGIN_MAX_ATTEMPTS` | `5` | Senhas erradas seguidas antes de bloquear o login do usuário |
| `LOGIN_LOCKOUT_SECONDS` | `300` | Duração do bloqueio |
| `LOG_LEVEL` | `INFO` | Nível mínimo dos logs (`DEBUG`, `INFO`, `WARNING` ou `ERROR`) |

## API

A documentação interativa fica em `/docs` (Swagger UI). As rotas marcadas com 🔒 exigem o cabeçalho `Authorization: Bearer <token>`, com o token recebido no login.

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Informa se o processo da API está respondendo e qual versão está rodando. Não verifica o banco |
| `GET` | `/metrics` | Métricas no formato do Prometheus. Fica fora do Swagger |
| `POST` | `/auth/register` | Cadastra um usuário |
| `POST` | `/auth/login` | Confere a senha, abre o cofre e devolve o token da sessão |
| `POST` | `/auth/logout` 🔒 | Encerra a sessão e descarta a chave do cofre |
| `GET` | `/auth/me` 🔒 | Usuário da sessão |
| `GET` `POST` | `/categories` 🔒 | Lista ou cria categorias |
| `PUT` `DELETE` | `/categories/{id}` 🔒 | Renomeia ou exclui uma categoria. As credenciais dela ficam sem categoria |
| `GET` | `/credentials` 🔒 | Lista as credenciais (só título e categoria). Aceita `q` (busca no título) e `category_id` |
| `POST` | `/credentials` 🔒 | Cria uma credencial |
| `GET` `PUT` `DELETE` | `/credentials/{id}` 🔒 | Abre (decifra), altera ou exclui uma credencial |
| `POST` | `/credentials/{id}/copied` 🔒 | Registra no histórico que a senha foi copiada |
| `GET` | `/audit` 🔒 | Histórico de ações do usuário, do mais recente ao mais antigo (`limit` de 1 a 200) |

Credenciais e categorias de outro usuário respondem `404`, como se não existissem. As respostas das rotas privadas levam `Cache-Control: no-store`, para que o navegador não guarde senhas em cache.

## Segurança do cofre

```mermaid
flowchart LR
    P[Senha mestra] -->|Argon2id + hash salt| H[(password_hash)]
    P -->|Argon2id + encryption_salt| K[Chave AES-256]
    K -.->|só na memória, enquanto a sessão existe| S[Sessão]
    S -->|AES-256-GCM| C[(encrypted_data + nonce)]
```

| Decisão | Motivo |
|---|---|
| A chave do cofre é derivada da senha mestra no login (Argon2id) e nunca é gravada | Quem tem acesso só ao banco, ou a um backup dele, não consegue abrir as credenciais |
| Salts diferentes para o hash de login e para a chave | O hash guardado no banco não serve para chegar à chave |
| AES-256-GCM com um nonce novo a cada gravação | Cifra e autentica: um dado alterado no banco é detectado ao abrir |
| Id do usuário e da credencial como dado associado do GCM | Um dado cifrado copiado para outra linha ou outro usuário não abre |
| Token aleatório que aponta para uma sessão na memória, com validade de 30 minutos | O token não carrega a chave. Logout, expiração ou reinício da API descartam a chave |
| Mesma resposta e mesmo tempo para usuário inexistente e senha errada | Não revela quais nomes de usuário existem |
| Bloqueio do login após 5 senhas erradas seguidas, por 5 minutos | Dificulta descobrir a senha por tentativa e erro |
| Título da credencial em texto puro | Permite listar e buscar sem decifrar cada item. Por isso, a interface avisa que dados sensíveis vão nos outros campos |
| Histórico de ações (`audit_logs`) | Mostra ao usuário quem abriu, copiou ou alterou cada credencial, e as tentativas de login com senha errada |

A senha mestra não pode ser recuperada. Sem ela, o cofre não abre, nem para quem administra o servidor.

## Interface web

A página em <http://127.0.0.1:8000/> é o cliente do cofre:

- **Entrar e criar conta.** Depois do cadastro, o login acontece automaticamente.
- **Cofre.** Lista com busca pelo título e filtro por categoria. Criar, abrir, editar e excluir credenciais.
- **Senhas.** Mostrar e ocultar, copiar (a área de transferência é limpa após 30 segundos, quando o navegador permite) e gerar uma senha aleatória de 20 caracteres com o gerador criptográfico do navegador.
- **Categorias.** Criar, renomear e excluir.
- **Histórico.** As 100 ações mais recentes, incluindo tentativas de login com senha errada.
- **Status da API.** Indica se a API está no ar e qual versão está rodando.

| Decisão | Motivo |
|---|---|
| A página só usa a API pública | Não há regra de negócio na interface, então a futura interface desktop poderá usar os mesmos endpoints |
| Servida pela própria API, na mesma imagem | Passa pelos mesmos testes, deploy e rollback, sem um serviço a mais para operar |
| Sem framework e sem dependências novas | Evita um processo de build separado e dependências de terceiros em uma tela que recebe senhas |
| Sem scripts de terceiros, com `Content-Security-Policy` | A página só carrega arquivos da própria API, e um script injetado não é executado |
| Dados da API entram na página só como texto (`textContent`) | Um título com HTML ou `<script>` aparece como texto e não é interpretado |
| Token no `sessionStorage` | Fica só na aba aberta e some ao fechá-la |

O Swagger em `/docs` carrega seus arquivos de uma CDN, então essa regra de segurança vale apenas para a página principal.

## Banco de dados

### Tabelas

| Tabela | Conteúdo |
|---|---|
| `users` | Usuários, com o hash da senha e o salt usado para derivar a chave de criptografia |
| `categories` | Categorias de credenciais de cada usuário |
| `credentials` | Credenciais de cada usuário. O título fica em texto puro; usuário, senha, endereço e notas ficam cifrados em `encrypted_data` |
| `audit_logs` | Histórico de ações: login, tentativas com senha errada e ações sobre as credenciais. Guarda o título, para continuar legível depois que a credencial é excluída |

### Migrações

O Alembic mantém o histórico de alterações do banco em `backend/migrations/versions/`. Para alterar uma tabela:

1. Altere o modelo em `backend/app/models/`.
2. Com o banco atualizado, gere a migração: `alembic revision --autogenerate -m "descreva a mudanca"`.
3. Revise o arquivo gerado, porque o gerador não cobre todos os casos.
4. Aplique com `alembic upgrade head`.

## Imagem Docker

A imagem da API foi montada com estas decisões:

| Decisão | Motivo |
|---|---|
| Build multi-stage | A instalação das dependências acontece em um estágio separado, e só o resultado vai para a imagem final |
| Base `python:3.12-slim` fixada por digest | Imagem enxuta, na mesma versão do Python usada no CI. O digest garante que o mesmo Dockerfile gere sempre a mesma base, e o Dependabot propõe as atualizações |
| `apt-get upgrade` no estágio final | Aplica as correções de segurança do Debian publicadas depois da imagem base, que o scan da imagem acusaria |
| Dependências de produção separadas | Ferramentas de teste não entram na imagem: são 27 pacotes de produção |
| Usuário sem privilégios (UID 1000) | Se a aplicação for invadida, o atacante não é root dentro do contêiner |
| `.dockerignore` como lista de permissão | Só o código, as migrações e o `requirements.txt` entram no build, então arquivos como `.env` ou bancos locais não vão para a imagem |
| Nenhum segredo na imagem | `DATABASE_URL` é informada ao rodar o contêiner e não fica gravada nas camadas |
| `HEALTHCHECK` em `/health` | O Docker sabe se a API está respondendo, não apenas se o processo existe |

A imagem final ocupa cerca de 350 MB, segundo o `docker image inspect`. As correções de segurança do Debian acrescentam cerca de 17 MB.

## Docker Compose

| Decisão | Motivo |
|---|---|
| Banco sem porta publicada | Só os serviços da rede do Compose alcançam o PostgreSQL |
| API publicada só em `127.0.0.1` | A API fica acessível nesta máquina, não na rede local |
| Migrações em um serviço separado | A API só inicia depois que o banco está na versão certa |
| `depends_on` com condição | A ordem depende de o banco estar pronto, não apenas de o contêiner existir |
| Volume nomeado para o banco | Os dados sobrevivem quando os contêineres são recriados |
| API com sistema de arquivos somente leitura | Um invasor não consegue alterar o código nem gravar fora de `/tmp` |
| Sem capabilities do Linux e `no-new-privileges` | A API roda sem privilégios extras do sistema e não consegue obtê-los |
| Variáveis com `:?` | Falta de configuração interrompe a subida com uma mensagem clara |

## Observabilidade

```mermaid
flowchart LR
    U[Usuário] --> API
    subgraph App[Stack principal]
        API[API FastAPI] --> DB[(PostgreSQL)]
    end
    subgraph Obs[docker-compose.observability.yml]
        P[Prometheus] -->|coleta /metrics a cada 15 s| API
        A[Grafana Alloy] -->|lê a saída dos contêineres| D[Docker]
        A -->|envia| L[Loki]
        G[Grafana] --> P
        G --> L
    end
    API -. logs JSON .-> D
```

### Como executar

Com o `GRAFANA_ADMIN_PASSWORD` definido no `.env`:

```bash
docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --build --wait
bash scripts/demo-traffic.sh        # gera tráfego, erros e uma tentativa de força bruta
bash scripts/observability-check.sh # confere que tudo está chegando
```

| Serviço | Endereço | Função |
|---|---|---|
| Grafana | <http://127.0.0.1:3000> (usuário `admin`) | Dashboard "SecureVault — Visão geral", que é a página inicial |
| Prometheus | <http://127.0.0.1:9090> | Métricas, consultas e estado dos alertas (`/alerts`) |
| Loki | só na rede interna | Armazena os logs por 7 dias |
| Alloy | só na rede interna | Coleta os logs dos contêineres deste projeto do Compose |

Para desligar, use o mesmo par de arquivos: `docker compose -f docker-compose.yml -f docker-compose.observability.yml down`.

### Dashboard

O dashboard fica em [observability/grafana/dashboards/securevault.json](observability/grafana/dashboards/securevault.json) e é carregado automaticamente, junto com as fontes de dados. Alterá-lo exige um PR, porque a edição pela interface do Grafana está desativada.

| Seção | Painéis |
|---|---|
| Visão geral | API no ar, versão em execução, tráfego, taxa de erros 5xx, latência p95 e sessões ativas |
| Tráfego e erros | Requisições por rota, respostas por status, taxa de erros 5xx e 4xx, requisições em andamento |
| Latência | Percentis p50, p95 e p99, e p95 por rota |
| Consumo de recursos | CPU, memória e descritores de arquivo do processo da API |
| Cofre e segurança | Logins por resultado (aceitos, senha errada, bloqueados), ações no cofre, alertas e logins recusados |
| Logs | Logs da API e erros e avisos de todos os serviços |

### Métricas da API

| Métrica | Tipo | Rótulos | Uso |
|---|---|---|---|
| `http_requests_total` | Contador | `method`, `route`, `status` | Tráfego e taxa de erros |
| `http_request_duration_seconds` | Histograma | `method`, `route` | Latência (percentis) |
| `http_requests_in_progress` | Gauge | | Saturação |
| `securevault_logins_total` | Contador | `result` (`success`, `failure`, `locked`) | Logins e tentativas de força bruta |
| `securevault_audit_events_total` | Contador | `action` | Uso do cofre |
| `securevault_active_sessions` | Gauge | | Cofres abertos |
| `securevault_app_info` | Gauge | `version` | Versão em execução |
| `process_*` | Vários | | CPU, memória e descritores de arquivo do processo |

O rótulo `route` usa o modelo da rota (`/credentials/{credential_id}`), e não o caminho real. Com um rótulo por id, o número de séries cresceria a cada credencial criada. Caminhos inexistentes ficam todos em `route="unmatched"`. O healthcheck e a própria coleta (`/health` e `/metrics`) não entram nas métricas de tráfego, para que o painel mostre só o uso real.

### Logs

Cada linha é um objeto JSON:

```json
{"timestamp": "2026-12-08T01:23:28.268+00:00", "level": "warning", "logger": "securevault.request", "message": "request", "request_id": "9f0c…", "method": "POST", "route": "/auth/login", "status": 401, "duration_ms": 92.4}
```

- Toda resposta traz o cabeçalho `X-Request-ID`, que também está no log. Quem envia um `X-Request-ID` válido recebe o mesmo id de volta, o que permite seguir uma requisição de ponta a ponta.
- Requisições com status 4xx são registradas como `warning`, e as com 5xx como `error`. O nível vira um rótulo no Loki, para filtrar sem ler cada linha.
- Os logins recusados registram o nome de usuário, para identificar ataques a uma conta. Senhas, tokens e o conteúdo das credenciais nunca entram nos logs, e há um teste que confere isso.

No Grafana, em **Explore → Loki**, algumas consultas úteis:

| Consulta | Mostra |
|---|---|
| `{service="api", level="error"}` | Erros da API |
| `{service="api"} \| json \| status >= 400` | Requisições com erro |
| `{service="api"} \| json \| request_id="<id>"` | Tudo o que aconteceu em uma requisição |
| `{service="api"} \| json \| message=~"login (failed\|locked)"` | Logins recusados |

### Alertas

As regras ficam em [observability/prometheus/alerts.yml](observability/prometheus/alerts.yml), e o estado delas aparece no painel "Alertas" e em <http://127.0.0.1:9090/alerts>.

| Alerta | Dispara quando |
|---|---|
| `ApiDown` | O Prometheus não consegue coletar a API por 1 minuto |
| `HighErrorRate` | Mais de 5% das requisições terminam em 5xx por 5 minutos |
| `HighLatency` | O p95 da latência passa de 1 segundo por 5 minutos |
| `LoginBruteForce` | Mais de 10 logins recusados em 5 minutos. O `demo-traffic.sh` dispara este alerta de propósito |

Não há envio de notificações (Alertmanager): os alertas são acompanhados pelo dashboard.

## Pipeline de CI

O pipeline roda a cada push e pull request para a `main`:

1. **`test`:** instala as dependências e executa o `pytest`.
2. **`docker`:** roda somente se os testes passarem. Valida a stack completa em um ambiente descartável:
   1. Valida o `Dockerfile` com o hadolint.
   2. Gera a imagem e sobe a stack com o PostgreSQL, usando o `.env.example`.
   3. Confere se as migrações correspondem aos modelos (`alembic check`).
   4. Executa o `scripts/smoke-test.sh`.
   5. Confere se a interface web e seus arquivos são servidos pela imagem.
   6. Executa o `scripts/vault-e2e.sh`: cadastro, login, categoria, credencial, histórico e logout no PostgreSQL. O teste também lê o banco com `pg_dump` e falha se a senha aparecer em texto puro.
   7. Sobe a stack de observabilidade e executa o `scripts/observability-check.sh`, que confere se as métricas chegam ao Prometheus, se os logs chegam ao Loki e se o Grafana tem o dashboard e as fontes de dados.
   8. Em caso de falha, mostra os logs dos serviços.

## Pipeline DevSecOps

O workflow [security.yml](.github/workflows/security.yml) analisa cada camada do sistema. Ele roda em todo pull request e push na `main`, toda segunda-feira (para pegar vulnerabilidades publicadas depois do último commit) e dentro do CD, antes de publicar uma versão.

```mermaid
flowchart LR
    PR[Pull request] --> CI[CI: testes, imagem, smoke e e2e]
    PR --> SEC
    subgraph SEC[Security]
        direction TB
        SAST[sast: Bandit]
        CQL[codeql: Python, JavaScript e workflows]
        GL[secrets: Gitleaks no histórico]
        DEP[dependencies: pip-audit e Trivy]
        IMG[container: Trivy na imagem e no Dockerfile]
    end
    CI --> M{Checks obrigatórios}
    SEC --> M
    M -- passaram --> MAIN[Merge na main]
    SEC -. SARIF .-> TAB[Aba Security do GitHub]
```

| Job | Ferramenta | O que analisa | Bloqueia o merge quando |
|---|---|---|---|
| `sast` | Bandit | Código Python da API (SAST) | Há achado de severidade média ou alta |
| `codeql` | CodeQL (`security-extended`) | Código Python, JavaScript da interface e os próprios workflows | Não bloqueia: os alertas aparecem no PR e na aba Security |
| `secrets` | Gitleaks | Todo o histórico do Git | Há qualquer segredo, mesmo em um commit antigo |
| `dependencies` | pip-audit e Trivy | Pacotes Python de produção e de teste | Há vulnerabilidade conhecida (pip-audit) ou alta/crítica (Trivy) |
| `container` | Trivy | Dockerfile (configuração) e a imagem gerada (sistema e pacotes) | Há configuração insegura alta/crítica, ou vulnerabilidade alta/crítica **com correção disponível** |

Decisões:

- **Resultados em SARIF na aba Security.** Os achados ficam em um só lugar, com histórico, e aparecem como anotações no PR.
- **Vulnerabilidades sem correção não bloqueiam.** Elas ficam visíveis na aba Security, mas bloquear por algo que ninguém pode corrigir apenas pararia o pipeline. As que têm correção bloqueiam, e o `apt-get upgrade` do Dockerfile aplica as correções do Debian.
- **Ferramentas fixadas por versão e digest.** Uma ferramenta de segurança comprometida ou alterada no registry não entra no pipeline sem passar por um pull request.
- **Falsos positivos ficam documentados no código.** Um `# nosec` sempre vem com a regra (por exemplo, `B105`) e com um comentário explicando o motivo.

Para rodar as mesmas análises localmente:

```bash
cd backend
pip install "bandit[sarif]==1.9.4" pip-audit==2.10.1
bandit -r app -ll
pip-audit -r requirements-dev.txt
cd ..
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.30.1 git /repo --redact
docker build -t securevault-api:scan backend
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 image --severity HIGH,CRITICAL --ignore-unfixed securevault-api:scan
```

## Pipeline de CD

O pipeline roda ao enviar uma tag no formato `vX.Y.Z`:

1. **`ci`:** executa o mesmo pipeline de CI dos pull requests.
2. **`security`:** executa as mesmas análises de segurança dos pull requests (veja [Pipeline DevSecOps](#pipeline-devsecops)).
3. **`publish`:** só roda se `ci` e `security` passarem. Ele confere se o commit da tag está na `main`, gera a imagem e a publica no GHCR.
4. **`deploy`:** baixa a imagem publicada pelo digest, sobe a stack no ambiente `homologacao` e executa o smoke test, conferindo a versão no ar.
5. **`release`:** cria a release no GitHub, com a referência e o digest da imagem. Só roda se o deploy passar.

### Ambiente de homologação simulado

O deploy roda no próprio runner do GitHub Actions: a stack sobe do zero, é verificada e é descartada ao final da execução. Por isso, ele prova que a versão publicada instala e funciona, mas não mantém um ambiente acessível depois do pipeline. O histórico de deploys fica em **Deployments**, na página do repositório.

O mesmo script pode ser usado em qualquer máquina com o Docker e as variáveis `POSTGRES_*` definidas:

```bash
bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:0.1.1 0.1.1
```

### Credenciais do pipeline

| Credencial | Onde fica | Quem usa |
|---|---|---|
| `GITHUB_TOKEN` | Criada pelo GitHub para cada execução e expira ao final dela | Publicação e download da imagem, criação da release |
| `POSTGRES_PASSWORD` | Secret do environment `homologacao`, em **Settings → Environments** | Somente o job `deploy` |

Nenhuma senha fica no repositório. O GitHub oculta os secrets nos logs, e cada job recebe apenas as permissões de que precisa. O secret deve conter só letras e números, porque também entra na URL de conexão. Sem ele, o deploy para com um erro e a release não é criada.

## Versionamento

As versões seguem o [versionamento semântico](https://semver.org/lang/pt-BR/), no formato `MAJOR.MINOR.PATCH`:

| Parte | Quando aumenta | Exemplo |
|---|---|---|
| `MAJOR` | Mudança incompatível na API | `1.4.2` → `2.0.0` |
| `MINOR` | Funcionalidade nova, compatível com a versão anterior | `1.4.2` → `1.5.0` |
| `PATCH` | Correção compatível com a versão anterior | `1.4.2` → `1.4.3` |

Enquanto o `MAJOR` for `0`, a API ainda é considerada instável e pode mudar entre versões `MINOR`.

Cada release publica a imagem `ghcr.io/lucasqueiroz10/securevault-api` com estas tags:

| Tag | Exemplo | Comportamento |
|---|---|---|
| Versão completa | `0.1.1` | Usada em deploys e rollbacks. Não deve ser reutilizada |
| `MAJOR.MINOR` | `0.1` | Acompanha a correção mais recente dessa linha |
| Commit | `sha-1a2b3c4` | Liga a imagem ao commit que a originou |

A tag `latest` não é publicada, para que um deploy sempre indique uma versão exata.

Para criar uma release a partir da `main` atualizada:

```powershell
git fetch origin
git tag -a v1.0.0 origin/main -m "Descreva a versão"
git push origin v1.0.0
```

## Rollback

Rollback é um novo deploy de uma versão anterior e exata, com as mesmas verificações de um deploy comum:

```bash
bash scripts/deploy.sh ghcr.io/lucasqueiroz10/securevault-api:0.1.1 0.1.1
```

O fluxo pode ser exercitado em **Actions → Rollback Drill**, ou com `bash scripts/rollback-drill.sh 0.1.1`. O exercício implanta a versão estável, grava um dado, tenta implantar uma versão com defeito, volta para a versão estável e confirma que o dado foi preservado.

O procedimento completo, os cuidados com o banco de dados e as evidências estão em [docs/rollback.md](docs/rollback.md).

## Proteção da `main`

A `main` é protegida por um ruleset do GitHub:

- Toda mudança entra por pull request.
- Os checks precisam passar antes do merge: `test` e `docker` (CI), `conventional-title` (título do PR) e `sast`, `secrets`, `dependencies` e `container` (segurança).
- A branch não pode ser apagada nem ter o histórico reescrito.

## Organização do trabalho

O fluxo completo, do surgimento de uma tarefa até a release, está no [CONTRIBUTING.md](CONTRIBUTING.md). Em resumo:

- **Trunk-based:** a `main` é o tronco, e cada mudança vem de uma branch curta (`tipo/descricao`).
- **Issues:** toda tarefa é uma issue, criada a partir de um modelo, com labels de tipo, papel e área.
- **Milestones:** um por entrega da disciplina (A1, A2 e A3), com a data de entrega.
- **Project board:** quadro Kanban com as issues de todas as fases.
- **Pull requests:** o título segue o padrão de commits, verificado pelo workflow `PR title`, e a descrição fecha a issue com `Closes #N`. O checklist do modelo de PR cumpre o papel de Qualidade na revisão.
- **Dependabot:** abre PRs semanais com atualizações de pacotes Python, da imagem base e das actions.
- **Vulnerabilidades:** são reportadas em privado, como descrito no [SECURITY.md](SECURITY.md).

As tarefas da A1 e da A2 foram feitas antes de o repositório usar issues. Elas aparecem como issues fechadas com a label `retroactive`, que apontam para os commits e PRs que entregaram cada uma.

Labels, milestones, issues e o board são criados pelo [scripts/github-setup.sh](scripts/github-setup.sh), que pode ser executado de novo sem duplicar nada:

```bash
gh auth login
gh auth refresh -s project
bash scripts/github-setup.sh
```

## Análise de riscos

Probabilidade e impacto em três níveis (baixo, médio e alto), avaliados para o uso atual: uma pessoa, a API só em `127.0.0.1`.

| # | Risco | Probabilidade | Impacto | Mitigação no projeto | Risco restante |
|---|---|---|---|---|---|
| R1 | Vazamento do banco ou de um backup | Média | Alto | Usuário, senha, endereço e notas cifrados com AES-256-GCM, com chave derivada da senha mestra que nunca é gravada. O teste e2e confere no `pg_dump` | Títulos e nomes de usuário ficam legíveis |
| R2 | Descoberta da senha mestra por tentativa e erro | Média | Alto | Argon2id, bloqueio após 5 erros, mesma resposta para usuário inexistente, alerta `LoginBruteForce` | Bloqueio por usuário, sem limite por IP |
| R3 | Um usuário acessar dados de outro | Baixa | Alto | Toda consulta filtrada pelo dono, `404` para dados alheios e testes de isolamento | Baixo |
| R4 | Script injetado na página (XSS) roubar o token | Baixa | Alto | `Content-Security-Policy` sem scripts de terceiros e dados exibidos com `textContent` | Token no `sessionStorage`, legível por um script que consiga rodar |
| R5 | Vulnerabilidade em dependência ou na imagem | Alta | Médio | pip-audit, Trivy, Dependabot e scan semanal, com bloqueio do que tem correção | Vulnerabilidades sem correção publicada |
| R6 | Segredo enviado ao repositório | Média | Alto | `.gitignore`, `.dockerignore` como lista de permissão, GitHub Secrets e Gitleaks em todo o histórico | Baixo |
| R7 | Versão com defeito em produção | Média | Médio | Testes, smoke test pós-deploy, imagens imutáveis por versão e rollback documentado e exercitado | Rollback manual, com a API fora do ar durante a troca |
| R8 | Perda da senha mestra pelo usuário | Média | Alto | Aviso no cadastro | Os dados do usuário ficam irrecuperáveis, por desenho |
| R9 | Perda de dados do banco | Baixa | Alto | Volume nomeado, preservado em deploys e rollbacks | **Não há backup automatizado** |
| R10 | Comprometimento da máquina pelo socket do Docker | Baixa | Alto | Só o Alloy acessa o socket, somente leitura, sem capacidades além da necessária | Quem controla o Alloy controla o Docker |
| R11 | Falha que ninguém percebe | Média | Médio | Métricas, logs, dashboard e quatro alertas, verificados no CI | Alertas sem notificação externa |
| R12 | Ferramenta do pipeline comprometida (supply chain) | Baixa | Alto | Imagens das ferramentas e da base fixadas por digest, permissões mínimas nos workflows e CodeQL nos próprios workflows | Actions fixadas por versão, não por commit |

Próximos passos, em ordem de prioridade: backup automatizado do banco (R9), HTTPS e limite de requisições por IP antes de qualquer exposição pública (R2 e R4), e notificação dos alertas (R11).

## Post-mortem: dependência ausente na imagem

Relatório no formato *blameless*: o foco está no processo que permitiu a falha, e não em quem a cometeu.

**Resumo.** Durante o desenvolvimento do cofre (PR #13), a API passou em todos os testes locais, mas o contêiner gerado a partir da mesma versão do código não subia. O pacote `cryptography`, usado na criptografia das credenciais, tinha sido instalado no ambiente virtual local, mas não estava no `requirements.txt`. A falha foi encontrada antes do commit e não chegou à `main` nem a uma release.

**Impacto.** Nenhum para usuários. Se tivesse chegado a uma release, o deploy teria falhado no healthcheck e no smoke test, e a versão anterior continuaria no ar.

**Linha do tempo (07/12/2026).**

| Momento | Evento |
|---|---|
| 1 | Código da criptografia escrito, e o `cryptography` instalado no `.venv` local |
| 2 | 51 testes passam no pytest local |
| 3 | A stack de teste do Docker Compose sobe, mas a API fica `unhealthy` |
| 4 | O log do contêiner mostra `ModuleNotFoundError: No module named 'cryptography'` |
| 5 | O pacote entra no `requirements.txt`, a imagem é gerada de novo, e o smoke test e o e2e passam |

**Causa raiz.** O ambiente virtual local tinha pacotes instalados à mão, fora dos arquivos de dependências. Os testes rodavam nesse ambiente, que não era igual ao da imagem. É o problema clássico do "funciona na minha máquina".

**O que funcionou.**

- Testar contra a stack completa antes do commit, e não só com o pytest.
- O healthcheck da imagem, que mostrou a falha em segundos.
- Logs claros no contêiner, que levaram direto à causa.
- Uma segunda rede de proteção: o job `test` do CI instala as dependências do zero a partir dos arquivos, e o job `docker` sobe a imagem real. Os dois teriam bloqueado o merge.

**Ações.**

| Ação | Situação |
|---|---|
| O job `docker` do CI sobe a imagem e roda o smoke test e o e2e antes de qualquer merge | Já existia, e foi ampliado com o e2e do cofre |
| O CD repete o smoke test na imagem publicada antes de criar a release | Já existia |
| Instalar dependências só pelos arquivos `requirements*.txt` e recriar o `.venv` ao trocar de branch | Prática adotada |
| Atualizar dependências por PR (Dependabot), passando pelo mesmo CI | Em uso |

**Ocorrência relacionada.** O PR #11 do Dependabot propôs trocar a imagem base para o Python 3.15. O job `docker` falhou e bloqueou o merge, e o PR foi fechado. Desde então, o Dependabot ignora trocas de versão do Python, que passam a ser uma decisão planejada.

## Limitações conhecidas

- Os testes automatizados rodam em SQLite. No PostgreSQL, o pipeline verifica as migrações e o fluxo do smoke test, mas não toda a suíte.
- `/health` não verifica o banco, então a API pode aparecer como saudável com o banco fora do ar.
- A senha do banco fica em variáveis de ambiente dos contêineres, visíveis para quem tem acesso ao Docker da máquina.
- A imagem publicada é gerada novamente a partir do commit da tag, então não é o mesmo artefato testado no job `docker` do CI. Por isso, o job `deploy` repete o smoke test na imagem publicada.
- O ambiente de homologação é simulado e temporário, então não há um servidor permanente. Os dados de cada deploy são descartados com o runner.
- O smoke test cria um usuário descartável a cada execução. Em um ambiente permanente, esses usuários se acumulariam.
- O rollback é iniciado por uma pessoa, e a API fica fora do ar durante a troca de versão.
- As sessões ficam na memória da API. Por isso, reiniciar a API ou fazer um deploy exige um novo login, e a API não pode rodar com mais de uma réplica sem um armazenamento de sessões compartilhado.
- A senha mestra não pode ser trocada: isso exigiria decifrar e cifrar de novo todas as credenciais do usuário.
- O título das credenciais não é cifrado, para permitir a busca.
- O bloqueio de login fica na memória e vale por nome de usuário. Não há limite por endereço IP.
- A API não usa HTTPS, por isso fica publicada apenas em `127.0.0.1`. Um ambiente público precisaria de HTTPS antes de receber senhas.
- O cadastro não tem limite de tentativas, o que seria necessário em um ambiente público.
- O Alloy lê o socket do Docker para coletar os logs. Quem controla esse socket controla o Docker da máquina, então o Alloy roda só na stack de observabilidade, com o socket somente para leitura e com todas as capacidades do Linux removidas, menos a necessária para gravar os próprios dados.
- O consumo de recursos no dashboard é o do processo da API. Não há métricas por contêiner (como as do cAdvisor) nem do PostgreSQL.
- O `/metrics` não exige autenticação. Ele fica acessível só em `127.0.0.1` e na rede interna do Compose, e não expõe dados de usuários.
- Os alertas não enviam notificações: falta um Alertmanager com um canal (e-mail, chat).
- Na primeira vez que o Alloy sobe, ele tenta enviar logs antigos dos contêineres, e o Loki recusa os que têm mais de 7 dias. Os avisos no log do Alloy são esperados.
- Voltar a imagem não desfaz migrações do banco. Veja os cuidados em [docs/rollback.md](docs/rollback.md).

## Roteiro DevOps

| Fase | Entrega | Situação |
|---|---|---|
| A1 | Repositório, testes e pipeline de CI | Concluída |
| A2 | Dockerfile otimizado | Concluída |
| A2 | Orquestração com Docker Compose | Concluída |
| A2 | Publicação da imagem no registry | Concluída |
| A2 | Deploy automático simulado | Concluída |
| A2 | Gestão de segredos no CI/CD | Concluída |
| A2 | Versionamento semântico | Concluída |
| A2 | Simulação documentada de rollback | Concluída |
| Geral | Interface para interação (web, com previsão de troca por desktop) | Em uso |
| A3 | Organização do repositório no GitHub | Concluída |
| A3 | Sistema completo: login, cofre cifrado, categorias e histórico | Concluída |
| A3 | Pipeline DevSecOps: SAST, segredos, dependências e contêiner | Concluída |
| A3 | Observabilidade: métricas, logs, dashboard no Grafana e alertas | Concluída |
| A3 | Documentação: arquitetura, pipeline, riscos e post-mortem | Concluída |
| A3 | Guia do fluxo completo ([docs/fluxo-completo.md](docs/fluxo-completo.md)) e release v1.0.0 | Concluída |
