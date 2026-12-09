# Práticas de DevOps do SecureVault

Este documento explica as práticas de DevOps aplicadas no projeto, o motivo de cada uma e onde encontrá-las no repositório. Para saber como executar a aplicação, consulte o [README](README.md).

## Containerização e pipeline da imagem

### Imagem imutável

O CI gera uma imagem única, que passa sem alterações por homologação e produção. Entre um ambiente e outro, muda apenas a configuração. Assim, o que foi testado é exatamente o que vai para produção, e o problema do "na minha máquina funciona" deixa de existir.

**No projeto:** a imagem é gerada a partir do [Dockerfile](backend/Dockerfile), e a configuração é informada ao iniciar o contêiner.

### Multi-stage build

A instalação das dependências acontece em um estágio descartável, e só o resultado vai para a imagem final. O que foi usado apenas durante o build fica de fora.

Hoje o ganho é pequeno, porque a aplicação não precisa de compilador, mas a estrutura já está pronta caso isso mude. O ganho concreto veio de não instalar o `pip` no ambiente virtual da aplicação, o que reduziu a imagem de 255 MB para 237 MB.

**No projeto:** os estágios `builder` e `runtime` do [Dockerfile](backend/Dockerfile).

### Cache de camadas

O Docker reaproveita cada passo do build até encontrar o primeiro que mudou, e refaz tudo a partir dele. Por isso, a ordem das instruções importa: o que muda pouco deve vir antes do que muda muito.

**No projeto:** o `requirements.txt` é copiado antes do código, então alterar o código não reinstala as dependências.

### Separação entre produção e desenvolvimento

Cada pacote na imagem representa mais peso e mais uma possível vulnerabilidade. Ferramentas de teste não têm utilidade em produção, então ficam de fora. Isso também reduz o que os scans de segurança precisam analisar.

**No projeto:** o [requirements.txt](backend/requirements.txt) tem apenas os pacotes de produção, e o [requirements-dev.txt](backend/requirements-dev.txt) acrescenta os de teste.

### Menor privilégio

Um processo deve ter apenas as permissões de que precisa. Se a API for invadida, um atacante sem acesso de root fica mais limitado dentro do contêiner.

O usuário é definido pelo número (UID), e não pelo nome, porque o Kubernetes só consegue verificar que um contêiner não roda como root a partir do número.

**No projeto:** a instrução `USER 1000:1000` do [Dockerfile](backend/Dockerfile).

## Segredos e configuração

### Segredos fora da imagem

As camadas de uma imagem ficam registradas e podem ser baixadas por quem tiver acesso ao registry. Um segredo gravado em uma camada continua recuperável mesmo que uma camada seguinte o apague. Por isso, credenciais só devem entrar quando o contêiner é iniciado.

**No projeto:** a `DATABASE_URL` não tem valor definido no [Dockerfile](backend/Dockerfile) e é informada ao rodar o contêiner.

### Lista de permissão no `.dockerignore`

Uma lista de bloqueio só protege contra o que alguém lembrou de listar. A lista de permissão faz o contrário: ignora tudo e libera apenas o necessário. Assim, um arquivo sensível novo fica de fora mesmo que ninguém se lembre dele.

**No projeto:** o [.dockerignore](backend/.dockerignore) libera apenas `app/` e `requirements.txt`.

### Fail fast

Se falta uma configuração obrigatória, a aplicação deve parar logo ao iniciar, com um erro claro. Isso é melhor do que subir aparentemente normal e falhar depois, quando a causa é mais difícil de identificar.

**No projeto:** a `DATABASE_URL` não tem valor padrão no [config.py](backend/app/core/config.py), então a aplicação não inicia sem ela.

## Verificação

### Healthcheck

Um processo pode continuar existindo com a API travada, então verificar apenas o processo não basta. O healthcheck pergunta à própria API se ela está respondendo. O deploy e o rollback automáticos dependem dessa informação para saber se uma versão nova está funcionando.

**No projeto:** o endpoint `/health` em [main.py](backend/app/main.py) e a instrução `HEALTHCHECK` do [Dockerfile](backend/Dockerfile).

### Lint e smoke test no pipeline

Cada verificação cobre uma etapa diferente:

| Verificação | O que garante |
|---|---|
| Lint do Dockerfile | Encontra problemas no `Dockerfile` antes do build |
| Build da imagem | Prova que a imagem pode ser gerada |
| Smoke test | Prova que a imagem gerada realmente sobe e responde |

A versão do hadolint, a ferramenta de lint, é fixada para que o resultado do pipeline não mude sozinho quando sair uma versão nova.

**No projeto:** o job `docker` do [ci.yml](.github/workflows/ci.yml).

## Orquestração e banco de dados

### Infraestrutura como código

Toda a infraestrutura necessária para rodar o projeto fica descrita em arquivos versionados, e não em passos manuais. Qualquer pessoa sobe o mesmo ambiente com um único comando, e cada mudança na infraestrutura passa por revisão e fica no histórico do Git.

**No projeto:** o [docker-compose.yml](docker-compose.yml) define a API, as migrações e o PostgreSQL.

### Ordem de inicialização baseada em saúde

Um contêiner iniciado não é um serviço pronto: o PostgreSQL leva alguns segundos para aceitar conexões. Se a API dependesse apenas de o contêiner existir, ela poderia falhar ao tentar usar um banco ainda indisponível. Por isso, cada serviço espera uma condição real.

**No projeto:** o `migrate` espera o `db` ficar saudável, e a `api` espera o `migrate` terminar com sucesso.

### Migrações versionadas

As alterações do banco ficam registradas em arquivos, assim como o código. Dessa forma, todo ambiente chega ao mesmo esquema pelo mesmo caminho, e cada alteração pode ser revisada.

A migração roda em um serviço separado, que termina ao concluir. Assim, a API não sobe com o banco desatualizado, e um erro de migração aparece antes de a versão nova receber tráfego.

Migrações geradas automaticamente precisam de revisão. Neste projeto, a revisão encontrou dois problemas: um valor padrão que só funcionava no PostgreSQL e um tipo enum que não era removido no `downgrade`, o que impediria reaplicar a migração.

**No projeto:** os arquivos em [backend/migrations/versions](backend/migrations/versions).

### Contêineres descartáveis, dados persistentes

Contêineres devem poder ser destruídos e recriados a qualquer momento, inclusive em uma atualização de versão. Os dados ficam fora deles, em um volume com ciclo de vida próprio.

**No projeto:** o volume `db-data`. O comando `docker compose down` preserva os dados, e `docker compose down -v` os apaga.

### Redução da superfície de ataque

Só deve ficar exposto o que precisa estar exposto, e cada camada limita o estrago caso a anterior falhe. Essa abordagem é chamada de defesa em profundidade.

| Medida | O que limita |
|---|---|
| Banco sem porta publicada | Ninguém fora da rede do Compose alcança o PostgreSQL |
| API publicada só em `127.0.0.1` | A rede local não alcança a API |
| Sistema de arquivos somente leitura | Um invasor não altera o código nem grava fora de `/tmp` |
| `cap_drop: ALL` | O processo não tem privilégios extras do Linux |
| `no-new-privileges` | O processo não consegue obter privilégios depois de iniciar |

**No projeto:** o bloco `x-api` e o serviço `db` do [docker-compose.yml](docker-compose.yml).

### Modelo versionado, segredo fora do Git

O `.env.example` documenta quais variáveis existem e fica no Git, apenas com valores fictícios. O `.env` real, com as senhas, nunca é versionado. Um segredo que entra no histórico do Git deve ser considerado vazado, mesmo que o commit seja apagado depois.

**No projeto:** o [.env.example](.env.example) e a regra do [.gitignore](.gitignore).

## Testes de integração no pipeline

### Ambiente efêmero

O pipeline sobe a stack inteira do zero a cada execução e a descarta no fim. Como nada sobrevive entre as execuções, um passo manual esquecido ou um resíduo de teste anterior não consegue esconder um problema.

**No projeto:** o passo `Start stack` do job `docker` no [ci.yml](.github/workflows/ci.yml). Ele usa o próprio `.env.example`, o que também prova que o modelo funciona.

### Detecção de divergência

Divergência (*drift*) é quando duas coisas que deveriam estar iguais deixam de estar, como os modelos do código e o esquema do banco. O `alembic check` compara os dois e falha se alguém alterou um modelo sem criar a migração.

**No projeto:** o passo `Check migrations match models` do [ci.yml](.github/workflows/ci.yml).

### Smoke test reaproveitável

O smoke test é um teste curto que confirma se o essencial funciona. Ele fica em um script, e não dentro do pipeline, para que a mesma verificação rode na máquina do desenvolvedor, no CI e depois de um deploy.

Neste projeto, o script cadastra um usuário e tenta cadastrá-lo de novo. O segundo pedido precisa ser recusado, o que prova que o primeiro foi realmente gravado no banco.

**No projeto:** o [scripts/smoke-test.sh](scripts/smoke-test.sh).

## Entrega contínua

### Versionamento semântico

O número da versão comunica o impacto da mudança: `MAJOR` indica incompatibilidade, `MINOR` indica funcionalidade nova e `PATCH` indica correção. Quem atualiza sabe o risco sem precisar ler todo o código. Enquanto o `MAJOR` for `0`, a API ainda é considerada instável.

**No projeto:** as tags `vX.Y.Z` e a seção de versionamento do [README](README.md).

### Release a partir de uma tag

A publicação acontece por uma ação explícita, e não a cada merge. A tag marca exatamente qual commit virou qual versão e fica no histórico do Git. Como uma tag pode apontar para qualquer commit, o pipeline também confere se o commit está na `main`, assim um trabalho não revisado não vira release.

**No projeto:** o gatilho `on.push.tags` e o passo `Check tag is on main` do [cd.yml](.github/workflows/cd.yml).

### Portão de qualidade reaproveitado

O CD executa o próprio CI antes de publicar, por meio de um workflow reutilizável. Se os dois fossem mantidos separados, poderiam divergir com o tempo, e a release acabaria com verificações diferentes das de um pull request.

**No projeto:** o gatilho `workflow_call` do [ci.yml](.github/workflows/ci.yml) e o job `ci` do [cd.yml](.github/workflows/cd.yml).

### Tags exatas em vez de `latest`

A tag `latest` muda de conteúdo a cada publicação. Com ela, não dá para saber o que está rodando, e voltar para "a versão anterior" não tem um significado preciso. Uma versão exata resolve os dois problemas, e é isso que permite um rollback confiável.

O digest vai além da tag: é o hash do conteúdo da imagem, então identifica aquele artefato mesmo que alguém reutilize o nome da tag.

**No projeto:** o `flavor: latest=false` do [cd.yml](.github/workflows/cd.yml) e o digest registrado em cada release.

### Credenciais temporárias e menor privilégio no pipeline

Uma senha guardada pode vazar e continua válida até alguém trocá-la. O `GITHUB_TOKEN` é criado para cada execução e expira ao final dela, então não há credencial de registry para armazenar.

O pipeline também segue o menor privilégio: por padrão, ele só lê o repositório, e cada job pede apenas o que precisa. Se um passo do job `publish` for comprometido, por exemplo, ele não consegue alterar o código nem criar releases.

**No projeto:** o bloco `permissions` de cada job do [cd.yml](.github/workflows/cd.yml).

### Rastreabilidade

Durante um incidente, a primeira pergunta é "o que está rodando agora?". A resposta deve estar a uma consulta de distância, sem depender de memória ou de anotações.

| Pergunta | Onde responder |
|---|---|
| Qual versão está no ar? | Endpoint `/health` |
| De qual commit veio esta imagem? | Tag `sha-*` e labels da imagem |
| Qual imagem pertence a esta release? | Referência e digest nas notas da release |

**No projeto:** a variável `APP_VERSION` no [Dockerfile](backend/Dockerfile) e no [config.py](backend/app/core/config.py).

## Deploy e gestão de segredos

### Gerenciador de segredos do CI/CD

A senha fica cifrada no GitHub e só é entregue ao pipeline durante a execução, sem passar pelo código. O GitHub também oculta o valor nos logs. Assim, quem lê o repositório não vê a senha, e trocá-la não exige nenhum commit.

**No projeto:** o secret `POSTGRES_PASSWORD`, usado no job `deploy` do [cd.yml](.github/workflows/cd.yml).

### Segredos por ambiente

Um secret do repositório fica disponível para qualquer workflow. Um secret de *environment* só é liberado para os jobs que declaram aquele ambiente, o que reduz quem pode acessá-lo. Cada ambiente também pode ter a própria senha, e assim um erro em homologação não expõe a de produção. O *environment* ainda registra o histórico de deploys e permite exigir aprovação manual.

Um segredo também deve ser exposto ao menor trecho possível. Por isso, a senha é declarada apenas no passo que faz o deploy, e não no job inteiro.

**No projeto:** a linha `environment: homologacao` e o bloco `env` do passo `Deploy published image` no [cd.yml](.github/workflows/cd.yml).

### Implantar exatamente o que foi publicado

O artefato é gerado uma vez e promovido entre as etapas. Se cada etapa gerasse a própria imagem, o que foi testado poderia ser diferente do que foi implantado. O deploy usa o digest, que identifica o conteúdo exato, e a opção `--no-build` faz o deploy falhar em vez de gerar outra imagem localmente.

**No projeto:** o [scripts/deploy.sh](scripts/deploy.sh) e a referência `imagem:versão@digest` no [cd.yml](.github/workflows/cd.yml).

### Verificação depois do deploy

Um deploy só termina quando se prova que a versão nova funciona. O smoke test verifica se a API responde, se a versão no ar é a esperada e se ela grava no banco. A conferência da versão evita um falso sucesso, em que o teste passa contra a versão antiga, que continuou rodando.

**No projeto:** o segundo argumento do [scripts/smoke-test.sh](scripts/smoke-test.sh).

### Portão antes da release

A ordem dos jobs funciona como uma sequência de portões: `ci`, `publish`, `deploy` e `release`. Se um falhar, os seguintes não rodam, então a release só é criada para uma versão que foi implantada e verificada.

**No projeto:** as declarações `needs` do [cd.yml](.github/workflows/cd.yml).

### Falhar sem derrubar o que está funcionando

Um problema ao obter a versão nova não deve afetar a versão em execução. Como o script baixa a imagem antes de trocar os contêineres, uma imagem inexistente interrompe o deploy com a versão anterior ainda no ar. Em caso de falha, o script também mostra os logs dos serviços, para facilitar o diagnóstico.

**No projeto:** a ordem dos comandos e o `trap` do [scripts/deploy.sh](scripts/deploy.sh).

## Rollback e resposta a falhas

### Rollback como um deploy comum

Voltar de versão não deve ser um procedimento especial, pensado às pressas durante uma crise. Com versões exatas, rollback é o mesmo deploy de sempre apontando para outro número, com as mesmas verificações. Assim, o caminho de volta já é testado a cada release.

**No projeto:** o mesmo [scripts/deploy.sh](scripts/deploy.sh) serve para os dois casos.

### Exercitar a falha

Um plano de recuperação que nunca foi executado é apenas uma hipótese. O exercício provoca a falha de propósito, em um ambiente seguro, para confirmar que a volta funciona e medir quanto tempo leva. Esse tempo se relaciona ao MTTR (*Mean Time To Recovery*), o tempo médio de recuperação, uma das métricas DORA de desempenho em entrega de software.

**No projeto:** o [scripts/rollback-drill.sh](scripts/rollback-drill.sh) e o workflow [Rollback Drill](.github/workflows/rollback-drill.yml).

### Separar código e dados no rollback

Voltar o código é fácil, mas voltar o banco não é, porque desfazer uma migração pode apagar dados. Por isso, as migrações devem ser compatíveis com a versão anterior sempre que possível: primeiro se adiciona, e só em uma release posterior se remove o que ficou sem uso. Esse padrão é chamado de *expand and contract*.

**No projeto:** a seção sobre banco de dados em [docs/rollback.md](docs/rollback.md).

### Registrar falhas sem procurar culpados

Um registro de incidente (*post-mortem*) descreve o que aconteceu, a causa, o impacto e o que mudou depois. O foco fica no processo, e não em quem errou, porque um processo que permite um erro simples vai permiti-lo de novo. Depois do incidente com a tag, por exemplo, o comando passou a usar `origin/main`, o que evita o problema independentemente de quem criar a próxima tag.

**No projeto:** a seção de falhas reais em [docs/rollback.md](docs/rollback.md).

## Fluxo de trabalho no Git

### Branches curtas e `main` protegida

No desenvolvimento baseado em tronco (*trunk-based*), as mudanças ficam pouco tempo em branches e entram com frequência na `main`, que precisa estar sempre pronta para virar release. A proteção garante isso de forma automática: nada entra sem pull request e sem os checks aprovados. Uma regra que só depende de disciplina acaba sendo quebrada em um dia de pressa.

**No projeto:** o ruleset `main`, descrito no [README](README.md).

### Rastreabilidade: da issue à release

Cada mudança deveria responder a três perguntas: por que foi feita, o que mudou e quando chegou à produção. A issue registra o motivo, o pull request registra a mudança e o resultado do CI, e a tag registra a release. O `Closes #N` liga a issue ao PR, e a issue fecha sozinha no merge. Assim, quem chega ao projeto consegue partir de uma versão publicada e voltar até a decisão que a originou.

**No projeto:** os modelos em [.github/ISSUE_TEMPLATE](.github/ISSUE_TEMPLATE) e o [modelo de PR](.github/pull_request_template.md).

### Commits padronizados verificados pela máquina

O padrão Conventional Commits (`tipo: descrição`) deixa o histórico fácil de ler e indica que tipo de versão gerar: um `feat` pede uma minor, e um `fix`, uma patch. Como o título do PR vira a mensagem do merge na `main`, verificar o título já mantém o tronco padronizado. Como na proteção da `main`, essa regra é verificada por um workflow em vez de depender de disciplina.

**No projeto:** o [pr-title.yml](.github/workflows/pr-title.yml) e as regras do [CONTRIBUTING.md](CONTRIBUTING.md).

### Organização do repositório como código

Criar labels, milestones e issues pela interface do GitHub não deixa registro de como a organização foi montada, nem permite repeti-la. Um script idempotente faz isso de forma reprodutível: pode rodar de novo sem duplicar nada, e qualquer mudança na organização passa por pull request, como o resto do código. É o mesmo princípio da Infraestrutura como Código aplicado à gestão do projeto.

**No projeto:** o [scripts/github-setup.sh](scripts/github-setup.sh).

### Papéis em um projeto individual

Em um projeto com uma pessoa só, a separação entre Desenvolvimento, Qualidade e Operações não pode depender de pessoas diferentes. Por isso, ela é feita com etapas e ferramentas: as labels `role:` mostram qual papel cada tarefa exerce, o checklist do PR é a revisão de Qualidade, e o pipeline faz a verificação independente que um colega faria.

**No projeto:** as labels descritas no [CONTRIBUTING.md](CONTRIBUTING.md) e o checklist do [modelo de PR](.github/pull_request_template.md).

### Dependências atualizadas automaticamente

Uma vulnerabilidade nova pode aparecer em uma dependência que não mudou. O Dependabot abre um PR com a versão corrigida, e o PR passa pelo mesmo CI que qualquer mudança. Assim, atualizar vira rotina, e não um esforço grande feito raramente. As atualizações de pacotes Python são agrupadas em um único PR por semana, para não encher a fila.

**No projeto:** o [dependabot.yml](.github/dependabot.yml).

## Interface na esteira de entrega

### Interface como cliente da API

Quando a interface só consome uma API, ela pode ser trocada sem mexer nas regras de negócio. É isso que permite começar com uma página web e migrar depois para o desktop: o cliente muda, e os endpoints, os testes da API e o banco continuam os mesmos. Para a operação, a página também não é um sistema à parte, porque vai na mesma imagem e passa pelo mesmo pipeline.

**No projeto:** o [app.js](backend/app/static/app.js) usa apenas `/health` e `/auth/register`.

### Verificação compatível com o rollback

O smoke test roda depois de qualquer deploy, inclusive quando se volta para uma versão antiga. Se ele exigisse algo que só existe na versão nova, como a interface web, todo rollback para antes dela falharia na hora em que mais importa. Por isso, o smoke test verifica só o contrato comum entre as versões, e a checagem da interface fica no CI da versão atual.

**No projeto:** o [scripts/smoke-test.sh](scripts/smoke-test.sh) e o passo `Check web interface` do [ci.yml](.github/workflows/ci.yml).

### Política de segurança de conteúdo

A *Content-Security-Policy* (CSP) diz ao navegador de onde a página pode carregar recursos. Com `default-src 'self'`, um script injetado de outro site não é executado, o que importa em uma tela que recebe senhas. Isso exige manter o JavaScript e o CSS em arquivos próprios, e é uma das razões para a página não usar scripts de terceiros.

**No projeto:** a constante `WEB_HEADERS` em [main.py](backend/app/main.py).

## Segurança da aplicação e qualidade

### Segurança desde o projeto (*security by design*)

Algumas proteções não podem ser acrescentadas depois por uma ferramenta do pipeline, porque dependem de como os dados são guardados. Em um cofre de senhas, a decisão mais importante é que o servidor não precise conhecer a senha mestra para guardar os dados, e que o banco sozinho não sirva para abri-los. Um vazamento do banco ou de um backup expõe apenas dados cifrados.

**No projeto:** a chave é derivada da senha com Argon2id no login e fica só na memória da sessão. As credenciais são cifradas com AES-256-GCM, em [security.py](backend/app/core/security.py) e [sessions.py](backend/app/core/sessions.py).

### Defesa em profundidade

Nenhuma proteção sozinha é suficiente, então elas são combinadas em camadas: o dono de cada registro é conferido em toda consulta, o GCM detecta um dado alterado no banco, a CSP bloqueia scripts injetados, a interface trata tudo o que vem da API como texto, e as respostas com senhas não ficam em cache. Se uma camada falhar, as outras continuam protegendo.

**No projeto:** os repositórios em [backend/app/repositories](backend/app/repositories) filtram tudo pelo usuário, e a tabela "Segurança do cofre" do [README](README.md) resume as camadas.

### Testes que provam a propriedade de segurança

Testar que "a criptografia funciona" não basta: o que importa é que a senha não fique legível no banco. Por isso, o teste ponta a ponta lê o banco de verdade com `pg_dump` e falha se encontrar a senha em texto puro. O título, que é guardado em texto puro de propósito, serve de controle: se ele não aparece, o dump falhou, e o teste não pode passar por engano.

**No projeto:** o [scripts/vault-e2e.sh](scripts/vault-e2e.sh), executado no job `docker` do [ci.yml](.github/workflows/ci.yml), e os testes de isolamento entre usuários em [backend/tests](backend/tests).

### Pirâmide de testes

Os testes unitários e de API (pytest com SQLite) são rápidos e cobrem a maior parte das regras: criptografia, sessões, bloqueio de login, permissões e histórico. Os testes contra a stack completa (smoke test e teste ponta a ponta com PostgreSQL) são mais lentos e poucos, e verificam o que só aparece no ambiente real, como migrações, a imagem Docker e o banco de verdade.

**No projeto:** o job `test` roda a base da pirâmide, e o job `docker` roda o topo.

### Auditoria como fonte de observabilidade

O histórico de ações serve ao usuário, que vê quem abriu ou copiou cada senha, e também à operação: tentativas de login com senha errada ficam registradas e podem ser contadas. O bloqueio após tentativas seguidas reduz o risco, e o registro torna o ataque visível.

**No projeto:** a tabela `audit_logs` e a rota `/audit`.

## DevSecOps

### Shift left: segurança no início do ciclo

Quanto mais tarde um problema de segurança é encontrado, mais caro ele fica: em produção, pode já ter sido explorado. Por isso, as análises rodam em todo pull request, junto com os testes, e uma vulnerabilidade bloqueia o merge da mesma forma que um teste quebrado. A segurança deixa de ser uma revisão no fim do projeto e vira parte do fluxo normal.

**No projeto:** o [security.yml](.github/workflows/security.yml), com os checks exigidos pelo ruleset da `main`.

### Uma análise para cada camada

Cada ferramenta enxerga uma parte do sistema. O SAST lê o código que escrevemos, mas não vê as bibliotecas. A análise de dependências vê as bibliotecas, mas não o sistema operacional da imagem. O scan da imagem vê os pacotes do sistema, e a busca de segredos vê o histórico do Git, que nenhuma outra ferramenta olha. Juntas, elas cobrem o código, as dependências, a imagem, a configuração e o histórico.

**No projeto:** os jobs `sast`, `codeql`, `secrets`, `dependencies` e `container`, descritos no [README](README.md#pipeline-devsecops).

### Gate de segurança com critério explícito

Um gate que bloqueia tudo acaba sendo desligado. Um que não bloqueia nada é ignorado. O critério precisa ser claro e possível de cumprir: bloqueia o que é grave **e** tem solução, e mostra o resto. Vulnerabilidades sem correção publicada aparecem na aba Security, mas não param o pipeline, porque ninguém consegue corrigi-las ainda.

**No projeto:** a opção `--ignore-unfixed` do Trivy no gate da imagem, enquanto o relatório completo vai para a aba Security.

### Scan agendado

Uma dependência que era segura ontem pode ter uma vulnerabilidade publicada hoje, sem nenhuma mudança no código. Um pipeline que só roda em commits não percebe isso. O scan semanal reavalia a `main` com a base de vulnerabilidades atualizada.

**No projeto:** o gatilho `schedule` do [security.yml](.github/workflows/security.yml), em conjunto com o Dependabot.

### Cadeia de suprimentos (*supply chain*)

As ferramentas do pipeline também são dependências e podem ser comprometidas: uma imagem alterada no registry roda com acesso ao código e aos segredos do pipeline. Fixar as imagens por digest e a imagem base também garante que o que foi analisado é o que roda. Uma troca de versão sempre passa por um pull request.

**No projeto:** as variáveis `TRIVY_IMAGE` e `GITLEAKS_IMAGE` do [security.yml](.github/workflows/security.yml) e o `FROM ...@sha256:` do [Dockerfile](backend/Dockerfile).

### Falsos positivos tratados com transparência

Toda ferramenta de análise estática gera falsos positivos. Silenciar a ferramenta inteira esconderia os verdadeiros. A supressão é feita linha a linha, com a regra específica e o motivo escrito no código, e fica sujeita à revisão do PR.

**No projeto:** o `# nosec B105` em [audit_log.py](backend/app/models/audit_log.py), onde o Bandit confunde o nome da ação `password_copied` com uma senha.

### Segurança que se paga desde o primeiro uso

Ao ser executada pela primeira vez, a análise de dependências encontrou uma vulnerabilidade real (PYSEC-2026-4320 no `certifi`, usado nos testes), e o scan da imagem encontrou 7 vulnerabilidades altas do OpenSSL e do zstd que já tinham correção no Debian. Ambas foram corrigidas na mesma entrega, com a atualização do pacote e o `apt-get upgrade` no Dockerfile.

## Observabilidade

### Os três pilares: métricas, logs e alertas

Métricas respondem "quanto" e "com que frequência": são números baratos de guardar, bons para gráficos e alertas. Logs respondem "o que aconteceu" em um evento específico. Os alertas avisam quando uma métrica sai do normal, sem que alguém precise ficar olhando o dashboard. Um responde ao outro: o alerta avisa, o gráfico mostra quando começou, e o log explica a causa.

**No projeto:** métricas no Prometheus, logs no Loki, ambos no mesmo [dashboard](observability/grafana/dashboards/securevault.json), e as regras em [alerts.yml](observability/prometheus/alerts.yml).

### Sinais de ouro (*golden signals*)

O livro de SRE do Google resume a saúde de um serviço em quatro sinais: **latência**, **tráfego**, **erros** e **saturação**. São os sinais que o usuário sente. O dashboard começa por eles, e os painéis de negócio (logins, ações no cofre) vêm depois.

**No projeto:** a seção "Visão geral" do dashboard e as métricas `http_requests_total`, `http_request_duration_seconds` e `http_requests_in_progress`, mais o consumo de CPU e memória do processo.

### Percentis em vez de média

A média esconde quem espera mais. Se 95 requisições levam 10 ms e 5 levam 2 s, a média é de cerca de 110 ms, e ninguém teve essa experiência. O p95 mostra que 5% dos usuários esperam 2 s. O histograma guarda a distribuição dos tempos, e o Prometheus calcula os percentis a partir dele.

**No projeto:** o painel "Latência (percentis)" e o alerta `HighLatency`, que usam o p95.

### Cardinalidade sob controle

Cada combinação de rótulos é uma série guardada pelo Prometheus. Um rótulo com o caminho real (`/credentials/<id>`) criaria uma série por credencial, e o consumo de memória cresceria sem limite. Os rótulos usam valores de um conjunto pequeno e conhecido: o modelo da rota, o método e o status.

**No projeto:** a função `_route_of` em [observability.py](backend/app/core/observability.py), que usa o modelo da rota, e o rótulo `unmatched` para caminhos inexistentes.

### Logs estruturados e id de correlação

Um log em texto livre só pode ser lido. Um log em JSON pode ser filtrado por campo: todas as respostas 500 de uma rota, ou tudo de uma requisição. O id da requisição (`X-Request-ID`) volta na resposta e está em cada linha do log. Com ele, a reclamação de um usuário leva direto às linhas daquela requisição.

**No projeto:** o `JsonFormatter` e o middleware `observe_request` em [observability.py](backend/app/core/observability.py).

### Logs sem dados sensíveis

Logs são copiados para vários lugares e guardados por mais tempo que os dados da aplicação. Uma senha em um log vaza por um caminho que ninguém está vigiando. O que entra no log é escolhido campo a campo, e um teste falha se uma senha aparecer.

**No projeto:** o teste `test_logs_never_contain_passwords` em [test_observability.py](backend/tests/test_observability.py).

### Observabilidade como código

Dashboards montados à mão na interface se perdem quando o volume é recriado e não passam por revisão. Aqui, as fontes de dados, o dashboard, a coleta e os alertas são arquivos versionados, carregados automaticamente quando a stack sobe. A edição pela interface do Grafana está desativada: uma mudança no dashboard passa por pull request, como o código.

**No projeto:** a pasta [observability](observability) e o [docker-compose.observability.yml](docker-compose.observability.yml).

### Telemetria testada no pipeline

Uma telemetria quebrada só é percebida quando alguém precisa dela, geralmente durante um incidente. O CI sobe a stack de observabilidade e confere, de ponta a ponta, que as métricas chegam ao Prometheus, que os logs chegam ao Loki e que o Grafana tem o dashboard e as fontes de dados funcionando.

**No projeto:** o [scripts/observability-check.sh](scripts/observability-check.sh), no job `docker` do [ci.yml](.github/workflows/ci.yml), e os testes de métricas e logs em [test_observability.py](backend/tests/test_observability.py).

### Alertar pelo sintoma

Os alertas olham para o que o usuário sente (API fora do ar, erros, lentidão) e para um risco de segurança concreto (força bruta), e não para causas internas, como CPU alta. Uma CPU a 90% sem impacto no usuário não precisa acordar ninguém. Uma latência alta precisa, qualquer que seja a causa.

**No projeto:** as quatro regras em [alerts.yml](observability/prometheus/alerts.yml).

## Documentação e aprendizado com falhas

### Documentação como parte da entrega

A documentação fica no mesmo repositório do código e muda no mesmo pull request. Assim, ela não fica para trás: uma rota nova chega com a linha dela na tabela da API, e um workflow novo chega com a explicação no README. Diagramas em Mermaid são texto, então também passam por revisão e aparecem no histórico.

**No projeto:** o [README](README.md), este documento, o [CHANGELOG](CHANGELOG.md) e os diagramas de arquitetura e do pipeline.

### Análise de riscos

Segurança absoluta não existe. O que existe é saber quais riscos foram reduzidos, como, e quais ficaram. A análise lista probabilidade, impacto, mitigação e risco restante, e termina com uma ordem de prioridade para os próximos passos. Deixar explícito o risco que ficou é o que permite decidir conscientemente aceitá-lo ou tratá-lo.

**No projeto:** a seção [Análise de riscos](README.md#análise-de-riscos).

### Post-mortem sem culpados (*blameless*)

Depois de uma falha, a pergunta útil não é "quem errou", e sim "o que no processo permitiu o erro, e o que o pegou". Um post-mortem registra a linha do tempo, a causa raiz, o que funcionou e as ações. Quando as pessoas não temem ser culpadas, elas relatam as falhas, e o processo melhora.

**No projeto:** o [post-mortem](README.md#post-mortem-dependência-ausente-na-imagem) da dependência ausente na imagem.

### Changelog e releases

Os commits contam como o código mudou. O changelog conta o que mudou para quem usa e opera o sistema, versão por versão, com links para as issues. Cada release no GitHub liga a versão à imagem publicada pelo digest.

**No projeto:** o [CHANGELOG.md](CHANGELOG.md) e a aba Releases.
