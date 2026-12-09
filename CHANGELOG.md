# Changelog

As mudanças de cada versão do SecureVault. O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), e as versões seguem o [versionamento semântico](https://semver.org/lang/pt-BR/).

## [1.0.0] - 2026-12-10

Primeira versão estável: o sistema está completo e a API passa a seguir o versionamento semântico sem a ressalva da versão `0.x`.

### Adicionado

- Login com sessão de 30 minutos, logout e bloqueio após 5 senhas erradas seguidas (#27).
- Cofre de credenciais cifrado com AES-256-GCM, com chave derivada da senha mestra por Argon2id (#28).
- Categorias e histórico de ações, incluindo tentativas de login com senha errada (#29).
- Interface web completa: login, cofre, busca, categorias, gerador de senhas e histórico (#30).
- Pipeline DevSecOps: Bandit, CodeQL, Gitleaks, pip-audit e Trivy, com resultados na aba Security (#31, #32).
- Métricas no formato do Prometheus, logs em JSON e id de correlação nas requisições (#33).
- Stack de observabilidade com Prometheus, Loki, Grafana Alloy e Grafana, com dashboard e alertas (#34).
- Teste ponta a ponta do cofre no PostgreSQL e verificação da observabilidade no CI.
- Modelos de issue e de PR, CONTRIBUTING, SECURITY, Dependabot e organização do repositório por script (#26).
- Arquitetura, pipeline completo, análise de riscos e post-mortem no README (#35), e guia para reproduzir o fluxo completo (#36).

### Alterado

- Imagem base fixada por digest, com as correções de segurança do Debian aplicadas no build.
- O CD só publica uma versão depois que as análises de segurança passam.
- Os checks de segurança e o título do PR passam a ser obrigatórios na `main`.

### Corrigido

- `certifi` atualizado para corrigir a vulnerabilidade PYSEC-2026-4320 (dependência de testes).

### Migração do banco

- Migração `0002`: coluna `credential_title` no histórico, índices, nome de categoria único por usuário e novos tipos de ação. Para voltar para a 0.2.0, veja [docs/rollback.md](docs/rollback.md).

## [0.2.0] - 2026-11-05

### Adicionado

- Interface web de cadastro, servida pela própria API (#25).

## [0.1.2] - 2026-11-05

### Adicionado

- Exercício de rollback por script e workflow, com o procedimento documentado (#24).

## [0.1.1] - 2026-11-05

### Adicionado

- Imagem Docker otimizada, Docker Compose com PostgreSQL e migrações (#20, #21).
- Publicação versionada no GHCR e deploy automático em homologação simulada (#22, #23).
- Configuração por variáveis de ambiente, sem segredos no código (#19).

[1.0.0]: https://github.com/LucasQueiroz10/securevault/compare/v0.2.0...v1.0.0
[0.2.0]: https://github.com/LucasQueiroz10/securevault/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/LucasQueiroz10/securevault/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/LucasQueiroz10/securevault/releases/tag/v0.1.1
