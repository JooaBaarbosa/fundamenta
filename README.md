# Fundamenta

Assistente de IA, local, para advogados brasileiros. A partir do relato de um caso, entrega uma
fundamentação jurídica estruturada com citações de legislação federal e de jurisprudência
vinculante, e cada citação é conferida por um verificador determinístico contra o acervo antes
de ser exibida. Também responde perguntas pontuais, sempre citando a fonte e com link para o
texto oficial.

Para quem: advogados que querem um primeiro mapa de fundamentos (artigos, súmulas, temas) antes
de aprofundar a pesquisa. Também é um projeto de portfólio de engenharia de IA: RAG híbrido,
agente com ferramentas, verificador de citações, avaliações medidas, testes e CI.

Este repositório roda apenas localmente (Docker Compose). Não há versão hospedada.

As avaliações (recuperação e ponta a ponta) estão prontas, mas ainda não foram executadas:
não há números publicados até agora. Ver "Resultados", em "Avaliações".

> Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial
> e o Diário Oficial. Não é aconselhamento jurídico.

## Demonstração

O repositório traz um usuário e um caso de demonstração (dados fictícios, criados pelo comando
`fundamenta-seed`, não são um caso real nem resultado de um cliente). A análise do caso demo vem
pré-gravada, então navegar por ela não gasta nenhum centavo de API.

Espaço reservado para o GIF ou vídeo da análise do caso demo (login, caso demo, abrir uma fonte).
Ainda não foi gravado: ver a lista de pendências em "Resultados".

## Como funciona

```
┌─────────────── Docker Compose (local) ───────────────┐
│  api (FastAPI), serve também o build do web           │
│   • auth • casos/mensagens • SSE • agente             │
│   • verificador de citações • medidor de custo        │
│        │                         │                    │
│        ▼                         ▼                    │
│  db (Postgres 18 + pgvector)   Claude API             │
│   schema app    (usuários, casos…)  (Haiku 5.5 padrão,│
│   schema acervo (normas, trechos)    Sonnet 5.5 opc.) │
│        ▲                                              │
│  ingest (CLI, sob demanda) ← _fontes/leis (sparse)    │
└───────────────────────────────────────────────────────┘
```

- **Ingestão:** lê os Markdown do acervo, divide a legislação em um trecho por artigo (com o
  caminho hierárquico, ex.: `CPC (Lei 13.105/2015) › Livro I › Título I › Capítulo VI › Art. 335`)
  e a jurisprudência em um trecho por súmula ou tema. Artigos revogados são gravados, mas ficam
  fora da busca por padrão. É idempotente por hash do texto e registra falhas de parsing em
  `ingest-relatorio.jsonl` sem interromper a carga.
- **Recuperação híbrida:** busca vetorial (top 50) e busca textual em português (top 50)
  combinadas por Reciprocal Rank Fusion (k = 60); devolve os 8 melhores trechos. Se a consulta já
  contém uma citação explícita ("art. 482 CLT"), esse trecho vem em primeiro lugar.
- **Agente:** laço próprio sobre o streaming do SDK `anthropic`, com no máximo 8 rodadas e três
  ferramentas (`buscar_legislacao`, `buscar_jurisprudencia`, `ler_artigo`). O modo "Pergunta"
  devolve uma resposta curta; o modo "Analisar caso" devolve uma análise estruturada (fatos
  relevantes, questões jurídicas com fundamentos e jurisprudência, teses possíveis, riscos e
  contrapontos, informações faltantes, próximos passos). O prompt manda citar apenas ids de
  trechos recebidos das ferramentas e declarar "não encontrei no acervo" em vez de supor.
- **Orçamento:** todo uso do LLM é medido a partir de `usage` e bloqueado ao atingir o teto por
  usuário ou o teto global, antes de chamar a API. Cada usuário tem no máximo uma resposta em
  andamento, e o teto é conferido antes de cada chamada; por isso o teto global pode ser
  ultrapassado em no máximo uma chamada por usuário com resposta em andamento. O contador de
  gasto fica no banco: `docker compose down -v` o zera junto com todos os dados.

## Como o verificador de citações funciona

É determinístico (sem chamada a LLM) e roda depois de cada resposta:

1. Citações por id (`T<id>`) precisam ter sido devolvidas por uma ferramenta nesta execução ou
   em uma resposta anterior do mesmo caso (o histórico enviado ao agente traz esses ids).
   Caso contrário recebem o selo "não fundamentada".
2. Citações em texto livre ("art. 7º, XXIX, da CF", "Súmula 331 do TST", "Lei 8.078/90",
   "Tema 497 do STF") são extraídas por regex e resolvidas por uma tabela curada de apelidos
   (`apelidos.yaml`, com os códigos e estatutos mais usados) e pelo índice do acervo. Um artigo
   citado sem norma na mesma frase herda a última norma citada antes no texto.
3. Cada citação recebe um selo:
   - **verificada:** por id, o trecho foi recuperado pelo agente e está vigente; em texto livre,
     citando só a norma ("Lei 8.078/90"), a norma existe no acervo e está em vigor; citando um
     artigo, súmula ou tema, o trecho existe, está vigente e também foi recuperado pelo agente;
   - **revogada:** por id, o trecho foi recuperado e está marcado como revogado; em texto livre,
     a norma citada (sem artigo) está revogada, ou o artigo citado existe e está revogado;
   - **fora do acervo:** a norma não está indexada (por exemplo, uma onda ainda não carregada);
   - **não fundamentada:** o id não foi recuperado pelo agente, o artigo citado não existe na
     norma indexada, ou existe e está vigente mas o agente não o recuperou.
4. A resposta traz um resumo por extenso (ex.: "12 citações · 11 verificadas · 1 revogada"), e
   cada selo aparece com um ícone e o nome do selo.

Limitação assumida: o verificador confere existência e vigência, não se o trecho sustenta a
afirmação. Essa checagem semântica só existe na avaliação offline (juiz LLM em amostra).

## Como rodar

### 0. Preparar a máquina (uma vez só)

- Docker Desktop instalado e **aberto**. Confira com `docker info`: ele precisa mostrar a versão do
  servidor. Se aparecer `failed to connect to the docker API`, o Docker Desktop está fechado.
- Opcional: uma chave da API da Anthropic. Sem ela o app sobe, mas o envio de mensagens
  fica desabilitado; o caso demo (já analisado) continua navegável.
- Só para a ingestão do acervo real no host (passo 5B): Git e [uv](https://docs.astral.sh/uv/).

A imagem Docker do app tem cerca de 3,9 GB (medido), porque usa o `torch` em versão só CPU para
os embeddings locais. O primeiro `build` baixa bastante coisa.

### 1. Clonar ou atualizar

```bash
git clone https://github.com/JooaBaarbosa/fundamenta.git && cd fundamenta
```

Se já tem o clone, rode `git status -sb`. Se aparecer `[behind N]`, atualize com
`git pull --ff-only`. Um clone desatualizado pode nem ter o `Dockerfile`, e aí não há o que buildar.

### 2. Liberar as portas 8000 e 5432

O app usa 8000 e o banco usa 5432. Rode `docker ps`: se outro projeto estiver em alguma delas,
pare-o com `docker compose down` na pasta dele. Sem isso, a subida falha com
`port is already allocated`.

### 3. Configurar o `.env`

Sem o arquivo `.env`, o `docker compose` nem começa (`env file ... not found`).

```bash
cp .env.example .env
```

Troque `JWT_SECRET` por um segredo aleatório com 32 caracteres ou mais; o app recusa subir com
o valor de exemplo ou com um segredo curto (o container sai com código 1). Para gerar um:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Se tiver, descomente `ANTHROPIC_API_KEY`. O `docker compose` já aponta `DATABASE_URL` do app
para o serviço `db`. O banco (porta 5432) e o app (porta 8000) só ficam acessíveis nesta máquina
(`127.0.0.1`), não na rede local, porque as credenciais do banco são as do exemplo.

Para a demonstração rápida (passo 5A), coloque também `EMBEDDING_MODEL=fake`.

### 4. Build e subida

```bash
docker compose up -d --build --wait
```

- O comando só termina quando o app está saudável. Confira com `docker compose ps`: `healthy`.
- O app sobe em <http://localhost:8000>; as migrações são aplicadas na partida.
- Erro de download durante o build é falha de rede: rode o mesmo comando de novo.
- Se o app parar, veja o motivo com `docker compose logs app --tail 20`. Quase sempre é o `JWT_SECRET`.

Quem já rodava uma versão anterior (Postgres 17) precisa recriar o volume do banco, porque o
Postgres 18 usa outro formato de dados e outro caminho dentro do volume. Isso apaga usuários,
casos e o acervo ingerido, que precisa ser ingerido de novo (passo 5):

```bash
docker compose down -v
docker compose up -d --build --wait
```

### 5. Carregar os dados

A ingestão vem **antes** do seed (passo 6): o seed recusa criar o caso demo se as normas citadas
não estiverem no banco (`Citação ... do caso demo não está no acervo; rode fundamenta-ingest antes`).

#### 5A. Demonstração rápida (fixtures do repositório, sem acervo e sem chave)

Com `EMBEDDING_MODEL=fake` no `.env` (passo 3):

```bash
docker compose run --rm -v ./backend/tests/fixtures/acervo:/acervo:ro app fundamenta-ingest --onda 1 --fonte /acervo --modelo fake --sem-checkout
```

Leva segundos e imprime o resumo (11 normas, 40 trechos).

No Windows com Git Bash, o caminho `/acervo` pode ser convertido em caminho do Windows (a
ingestão fica vazia); prefixe o comando com `MSYS_NO_PATHCONV=1`. No PowerShell não é preciso.

#### 5B. Acervo real

O acervo (`ctresb/leis`) fica fora do repositório, ao lado do projeto, em `../_fontes/leis`:

```bash
git clone --filter=blob:none --no-checkout https://github.com/ctresb/leis ../_fontes/leis
```

A ingestão faz o sparse checkout das pastas da onda 1 dentro do clone, então ela precisa de
um clone gravável. O caminho mais simples é rodá-la no host (o banco está exposto em
`localhost:5432`; crie `backend/.env` a partir do `.env`):

```bash
cd backend
uv sync
uv run fundamenta-ingest --onda 1 --fonte ../../_fontes/leis
```

Estimativa: o download do modelo de embedding (`intfloat/multilingual-e5-small`, cerca de
500 MB) e a indexação da onda 1 inteira levam de dezenas de minutos a algumas horas,
conforme a máquina. Para testar rápido, acrescente `--limite 200`.

Depois que o clone já estiver materializado (o acervo é montado somente leitura em
`/acervo`), também dá para ingerir de dentro do contêiner, com os modelos no volume
`hf-cache`:

```bash
docker compose run --rm app fundamenta-ingest --onda 1 --fonte /acervo --sem-checkout
```

No fim, o comando imprime o resumo da carga (normas, trechos, revogados, falhas e tempo).

### 6. Criar o usuário e o caso demo

```bash
docker compose run --rm app fundamenta-seed
```

Deve terminar com `Caso demo pronto.`

### 7. Conferir e entrar

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/   # 200
```

Acesse <http://localhost:8000> e entre com `demo@fundamenta.local` / `demo-fundamenta`
(usuário de demonstração).

### 8. Desligar

```bash
docker compose down        # os dados ficam nos volumes
docker compose down -v     # apaga também o banco (usuários, casos e acervo ingerido)
```

### Smoke E2E (sem chave de API, embedder falso)

Depois dos passos 1 a 6 no caminho 5A:

```bash
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```

## Avaliações

Duas avaliações medem o sistema, ambas geradas por `fundamenta-eval` e gravadas como relatório
Markdown em `docs/eval/`. As perguntas estão em `backend/evals/` e seus alvos são conferidos
contra o corpus por `verificar_alvos.py`.

1. **Recuperação (custo zero):** 60 perguntas com alvo esperado (artigo, súmula ou tema).
   Métricas: recall@8 e MRR. Compara busca híbrida, só vetorial e só textual, e os modelos
   `e5-small` e `bge-m3`. Meta inicial da v1: recall@8 de pelo menos 0,8.
2. **Ponta a ponta (paga):** 20 perguntas e 5 casos. Métricas: percentual de citações
   verificadas, percentual de citações esperadas presentes, resposta correta "fora do acervo" e
   um juiz (Haiku) em amostra que responde "a citação sustenta a afirmação?". Meta da v1: pelo
   menos 90% das citações verificadas.

Comandos (a partir de `backend/`, com o acervo já ingerido e o banco no ar):

```bash
uv run fundamenta-eval recuperacao                              # e5-small, gratuito
uv run fundamenta-eval recuperacao --modelo bge-m3              # requer ingestão com bge-m3
uv run fundamenta-eval ponta-a-ponta --estimar                  # só imprime o custo previsto
uv run fundamenta-eval ponta-a-ponta                            # Haiku, usa a API paga
uv run fundamenta-eval ponta-a-ponta --modelo sonnet            # Sonnet, usa a API paga
```

Custo previsto pelo `--estimar` (estimativa, nada é chamado): cerca de US$ 0,13 por rodada com
Haiku e cerca de US$ 2,26 com Sonnet, ambos já incluindo o juiz.

### Resultados

Esta seção será preenchida depois que o autor rodar os comandos acima. Nenhuma avaliação foi
executada até agora, então não há números a mostrar, e nenhum valor foi estimado ou inventado.

| Avaliação | Configuração | Resultado |
|---|---|---|
| Recuperação | e5-small, híbrida | a preencher (`docs/eval/`) |
| Recuperação | e5-small, vetorial | a preencher |
| Recuperação | e5-small, textual | a preencher |
| Recuperação | bge-m3, híbrida | a preencher |
| Ponta a ponta | Haiku 5.5 | a preencher |
| Ponta a ponta | Sonnet 5.5 | a preencher (opcional) |

Gasto real com a API até agora: US$ 0 (`GET /api/uso` retorna 0 no demo; testes e CI usam um
`FakeLLM` e nunca chamam a API paga). O orçamento total do projeto é de US$ 5.

Pendências que dependem do autor (rodadas longas, pagas ou que exigem julgamento):

- ingestão completa da onda 1 (horas) e registro da contagem de normas e trechos, falhas e tempo;
- revisão das perguntas de `backend/evals/recuperacao/perguntas.yaml`;
- rodada da avaliação de recuperação e da ponta a ponta, copiando as tabelas para esta seção;
- gravação do GIF ou vídeo da análise do caso demo.

### Verificação da v1

Última verificação final (todas sem chamar a API paga): backend com ruff, pyright e 343 testes
de pytest passando (unitários e de integração com Postgres 18 real, nenhum ignorado); web com
lint, 44 testes do Vitest e build; `docker compose up --build` mais o smoke Playwright (2 testes)
verde, usando o embedder falso e as fixtures pequenas.

## Decisões e trade-offs

- **Haiku 5.5 como padrão, Sonnet 5.5 como modo aprofundado:** Haiku custa uma fração do Sonnet
  (US$ 0,10 e 0,50 por milhão de tokens de entrada e saída, contra US$ 2 e 10), o que mantém o
  projeto dentro do orçamento. O Sonnet fica disponível para casos complexos; a avaliação de
  ponta a ponta existe justamente para medir a diferença entre os dois.
- **Embeddings locais, e5-small como padrão, bge-m3 como alternativa:** `multilingual-e5-small`
  (384 dimensões) é leve e roda na CPU, com custo zero. `bge-m3` (1024 dimensões) pode ser
  melhor (a confirmar na avaliação de recuperação), mas é mais pesado; as tabelas de embeddings são separadas por modelo para comparar os
  dois sem reingerir o texto.
- **Busca híbrida (vetorial + textual com RRF):** texto jurídico mistura termos exatos (número de
  artigo, nome de instituto) e paráfrases do leigo. A busca textual cobre o primeiro caso, a
  vetorial o segundo, e a fusão por rank dispensa calibrar pesos entre escalas diferentes. A
  avaliação de recuperação compara as três variantes.
- **Verificador determinístico em vez de LLM:** barato, reprodutível e auditável. O custo é a
  limitação semântica descrita acima.
- **Laço de agente próprio em vez do tool runner:** permite emitir eventos SSE a cada busca e
  usar um `FakeLLM` roteirizado nos testes.
- **Um trecho por artigo:** respeita a unidade que o advogado cita. Artigos muito longos são
  divididos por parágrafo repetindo o caput, mantendo a mesma chave lógica para `ler_artigo`.

## Limitações

- O verificador confere existência e vigência, não se o trecho sustenta a afirmação.
- O acervo é conversão automática (inclusive OCR) e pode ter erros; não substitui o Diário
  Oficial. Toda fonte exibida traz o link oficial.
- A v1 cobre a onda 1: Constituição, leis ordinárias, leis complementares e decretos-lei federais
  não revogados, e jurisprudência do STF, STJ, TST e TNU. Decretos, reguladores, normas
  estaduais e municipais ainda não estão no índice (citações a elas recebem o selo "fora do
  acervo").
- Artigos fora do formato esperado podem falhar no parser; as falhas vão para o relatório da
  ingestão.
- A ingestão roda na CPU e é lenta; o `--limite` serve para desenvolvimento.
- Um modelo menor pode ser insuficiente para análises complexas; use o modo aprofundado.
- O app é multiusuário, mas foi pensado para execução local, sem hospedagem.

## Próximas etapas

- Ondas 2 e 3 do acervo (decretos, reguladores, estaduais, municipais).
- Parecer versionado e exportação `.docx`.
- Rascunho de peças processuais.
- Upload de PDF do processo e redação automática de dados pessoais.
- Verificação semântica de citações em tempo real.
- Grafo de remissões entre artigos, servidor MCP, compartilhamento de casos, modo escuro e celular.

## Avisos

- **LGPD:** não cole dados pessoais reais de clientes ou partes. O texto das mensagens é
  enviado à API da Anthropic para gerar a análise; use casos anonimizados. A exclusão de um caso
  no app é física (apaga os dados do banco).
- **Custo:** cada análise chama um modelo pago. O app aplica tetos de gasto
  (`ORCAMENTO_USUARIO_USD` e `ORCAMENTO_TOTAL_USD` no `.env`); acompanhe o uso na interface.
- **Conteúdo:** informativo, gerado por IA a partir de conversões automáticas; confira a
  fonte oficial e o Diário Oficial.

## Créditos e licença

O código deste projeto é distribuído sob a licença MIT; veja [`LICENSE`](LICENSE).


O acervo de legislação e jurisprudência vem do repositório
[`ctresb/leis`](https://github.com/ctresb/leis), licença MIT, Copyright (c) 2026 João Davi.
Ele não é copiado para este repositório, exceto trechos pequenos usados como fixtures de teste
em `backend/tests/fixtures/acervo/`. Os modelos de embedding são
[`intfloat/multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small) e
[`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3).

Política de privacidade e termos de uso: o projeto roda apenas na máquina de quem o executa e
não coleta dados; o único envio externo é o texto das mensagens à API da Anthropic, conforme o
aviso de LGPD acima.
