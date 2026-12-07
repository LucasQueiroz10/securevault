# Política de segurança

## Versões suportadas

Apenas a versão mais recente publicada em [Releases](https://github.com/LucasQueiroz10/securevault/releases) recebe correções de segurança.

## Como reportar uma vulnerabilidade

Não abra uma issue pública. Use o reporte privado do GitHub em **Security → Report a vulnerability** ([link direto](https://github.com/LucasQueiroz10/securevault/security/advisories/new)).

Inclua, se possível:

- a versão afetada (o campo `version` de `/health`);
- os passos para reproduzir;
- o impacto esperado.

Nunca envie senhas reais, tokens ou o conteúdo de arquivos `.env`.

## Como o projeto se protege

- Dependências, código e imagem são analisados automaticamente no pipeline, e os resultados aparecem na aba **Security** do repositório.
- O Dependabot abre pull requests semanais com atualizações de dependências.
- Segredos ficam no Secrets Management do GitHub Actions e em variáveis de ambiente, nunca no código.
- A `main` só recebe mudanças por pull request, depois que os checks passam.
