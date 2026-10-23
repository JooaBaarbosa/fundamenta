# Fundamenta

Assistente de IA, local, para advogados brasileiros: analisa um caso, recupera trechos
de legislação e jurisprudência de um acervo próprio e responde com citações verificadas
(selos de vigência e de conferência), sempre com link para a fonte oficial.

## Como rodar

### Pré-requisitos

- Docker com Docker Compose.
- Git (para clonar o acervo) e [uv](https://docs.astral.sh/uv/) (para a ingestão no host).
- Opcional: uma chave da API da Anthropic. Sem ela o app sobe, mas o envio de mensagens
  fica desabilitado; o caso demo (já analisado) continua navegável.

### 1. Configurar o `.env`

```bash
cp .env.example .env
```

Edite `JWT_SECRET` (segredo aleatório com 32 caracteres ou mais) e, se tiver, descomente
`ANTHROPIC_API_KEY`. O `docker compose` já aponta `DATABASE_URL` do app para o serviço `db`.

### 2. Clonar o acervo

O acervo (`ctresb/leis`) fica fora do repositório, ao lado do projeto, em `../_fontes/leis`:

```bash
git clone --filter=blob:none --no-checkout https://github.com/ctresb/leis ../_fontes/leis
```

### 3. Subir o app

```bash
docker compose up -d --build --wait
```

O app sobe em <http://localhost:8000>; as migrações são aplicadas na partida.

### 4. Ingerir o acervo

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

### 5. Criar o usuário e o caso demo

```bash
docker compose run --rm app fundamenta-seed
```

### 6. Entrar

Acesse <http://localhost:8000> e entre com `demo@fundamenta.local` / `demo-fundamenta`.

### Smoke E2E (sem chave de API, embedder falso)

Com `EMBEDDING_MODEL=fake` no `.env`, usando só as fixtures pequenas do repositório:

```bash
docker compose up -d --build --wait
docker compose run --rm -v ./backend/tests/fixtures/acervo:/acervo:ro app \
  fundamenta-ingest --onda 1 --fonte /acervo --modelo fake --sem-checkout
docker compose run --rm app fundamenta-seed
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```

No Windows com Git Bash, o caminho `/acervo` pode ser convertido em caminho do Windows (a ingestão fica vazia); prefixe o
comando com `MSYS_NO_PATHCONV=1`.

### Avisos

- **LGPD:** não cole dados pessoais reais de clientes ou partes. O texto das mensagens é
  enviado à API da Anthropic para gerar a análise; use casos anonimizados.
- **Custo:** cada análise chama um modelo pago. O app aplica tetos de gasto
  (`ORCAMENTO_USUARIO_USD` e `ORCAMENTO_TOTAL_USD` no `.env`); acompanhe o uso na interface.
- **Conteúdo:** informativo, gerado por IA a partir de conversões automáticas; confira a
  fonte oficial e o Diário Oficial.
