# Como contribuir

Este documento descreve o fluxo de trabalho do SecureVault: como uma tarefa nasce, vira código e chega à produção. O projeto é individual, então a mesma pessoa cumpre os papéis de Desenvolvimento, Qualidade e Operações. Cada papel aparece como uma etapa do fluxo, e não como uma pessoa diferente.

## Fluxo de uma mudança

```mermaid
flowchart LR
    I[Issue] --> B[Branch curta a partir da main]
    B --> C[Commits padronizados]
    C --> P[Pull request com Closes #N]
    P --> CI{CI e segurança}
    CI -- falhou --> C
    CI -- passou --> R[Revisão pelo checklist]
    R --> M[Merge na main]
    M --> T[Tag vX.Y.Z]
    T --> CD[CD: publica e faz deploy]
```

1. **Issue:** toda tarefa começa como uma issue, criada a partir de um dos modelos (funcionalidade, defeito ou tarefa de DevOps), com labels e milestone.
2. **Branch:** sai da `main` e vive pouco tempo, no máximo alguns dias.
3. **Commits:** seguem o padrão descrito abaixo.
4. **Pull request:** o título segue o mesmo padrão dos commits, e a descrição tem `Closes #N`, para que a issue feche sozinha no merge.
5. **Verificação:** o CI roda os testes, o build da imagem, o smoke test e as análises de segurança. O merge fica bloqueado até tudo passar.
6. **Revisão:** o checklist do modelo de PR substitui a revisão de um colega (papel de Qualidade).
7. **Release:** uma tag `vX.Y.Z` na `main` dispara o CD (papel de Operações).

## Estratégia de branches: trunk-based

A `main` é o tronco e está sempre pronta para virar uma release. Não há branches longas como `develop` ou `release`. Cada mudança é pequena, entra por pull request e é integrada rápido, o que evita conflitos grandes e mantém o CI como fonte de verdade.

A `main` é protegida por um ruleset: só recebe mudanças por pull request, exige os checks obrigatórios e não aceita push forçado nem exclusão.

### Nomes de branch

`tipo/descricao-curta`, com o mesmo tipo do commit principal.

| Exemplo | Uso |
|---|---|
| `feat/vault-crud` | Nova funcionalidade |
| `fix/login-timeout` | Correção |
| `ci/security-scans` | Pipeline |
| `docs/architecture` | Documentação |
| `chore/github-organization` | Manutenção do repositório |

## Padrão de commits: Conventional Commits

```
tipo: descrição curta no imperativo, em inglês
```

| Tipo | Quando usar |
|---|---|
| `feat` | Nova funcionalidade para quem usa o sistema |
| `fix` | Correção de defeito |
| `test` | Testes novos ou ajustados |
| `refactor` | Mudança de código sem alterar o comportamento |
| `build` | Dockerfile, Compose, dependências |
| `ci` | Workflows do GitHub Actions |
| `docs` | Documentação |
| `chore` | Manutenção que não se encaixa nos outros tipos |

O padrão deixa o histórico legível e indica o tipo de versão a gerar: `feat` pede uma versão minor, `fix` pede uma patch, e uma mudança incompatível pede uma major. O workflow [pr-title.yml](.github/workflows/pr-title.yml) recusa pull requests com título fora do padrão.

## Labels

| Label | Significado |
|---|---|
| `type: feature`, `type: bug`, `type: devops`, `type: docs` | Tipo da tarefa |
| `role: dev`, `role: quality`, `role: ops` | Papel responsável |
| `area: app`, `area: ci-cd`, `area: infra`, `area: security`, `area: observability` | Parte do sistema |
| `priority: high` | Necessária para a próxima entrega |
| `dependencies` | PRs abertos pelo Dependabot |
| `retroactive` | Registro de uma tarefa feita antes de o repositório usar issues |

As labels, os milestones e as issues de cada fase são criados pelo script [scripts/github-setup.sh](scripts/github-setup.sh), para que a organização do repositório também fique versionada.

## Milestones

Cada entrega da disciplina é um milestone: **A1** (CI e conteinerização), **A2** (IaC e CD) e **A3** (DevSecOps, observabilidade e apresentação). O progresso de cada um aparece na aba Milestones e no Project board.

## Segurança

Nunca inclua senhas, tokens ou arquivos `.env` em commits, issues ou pull requests. Vulnerabilidades são reportadas como descrito no [SECURITY.md](SECURITY.md).
