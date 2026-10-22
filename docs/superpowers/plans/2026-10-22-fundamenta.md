# Fundamenta v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Assistente local para advogados que analisa casos e responde perguntas com citações de lei e jurisprudência verificadas contra o acervo `ctresb/leis`.

**Architecture:** Ingestão (CLI) divide o Markdown do acervo em trechos por artigo/súmula e grava em Postgres + pgvector com embeddings locais. Uma API FastAPI roda um agente Claude com ferramentas de busca híbrida (vetorial + textual, RRF), verifica as citações de forma determinística e transmite eventos via SSE para um frontend React de três colunas. Medidor de custo bloqueia chamadas acima de US$ 5.

**Tech Stack:** Python 3.14, uv, FastAPI, SQLAlchemy 2 + Alembic, psycopg 3, pgvector, sentence-transformers, anthropic SDK, argon2-cffi, PyJWT, pytest + testcontainers; React + TypeScript + Vite, Tailwind, shadcn/ui, TanStack Query, Vitest, Playwright; Docker Compose; GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-10-22-fundamenta-design.md` (ler antes de qualquer tarefa).

## Global Constraints

- `backend/pyproject.toml`: `requires-python = ">=3.14,<3.15"`; `backend/.python-version`: `3.14.8`.
- Execução apenas local via `docker compose up`; nenhum deploy.
- Orçamento LLM total **US$ 5**: nenhum teste/CI chama a API paga (usar `FakeLLM`); qualquer comando que gaste dinheiro exige aprovação explícita do usuário antes de rodar.
- Modelos: `claude-haiku-5-5` (padrão), `claude-sonnet-5-5` (modo aprofundado). Antes de escrever código com o SDK `anthropic`, carregar o skill `claude-api` e ler `python/claude-api/README.md`, `streaming.md` e `tool-use.md` — não usar formatos de memória.
- Preços (US$/MTok): Haiku 5.5 entrada 0,10 / saída 0,50; Sonnet 5.5 entrada 2,00 / saída 10,00; leitura de cache = 0,1 × entrada; escrita de cache = 1,25 × entrada.
- Embeddings só locais; modelo padrão `intfloat/multilingual-e5-small` (384 dims, prefixos `query: ` / `passage: `).
- O acervo nunca é copiado para o repositório, exceto os trechos pequenos em `backend/tests/fixtures/acervo/`.
- Identificadores, mensagens de UI e prompts em **português do Brasil**.
- Aviso fixo (texto exato): `Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial e o Diário Oficial.`
- Todo commit termina com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Comandos de backend rodam a partir de `backend/` (`uv run …`); de frontend, a partir de `web/` (`npm …`).

## Review Focus

1. **Lei que altera outra lei** cita artigos entre aspas ("passa a vigorar com a seguinte redação: “Art. 5º …”") — linhas de artigo citado não podem abrir novo trecho nem reiniciar a numeração. → teste em Task 4.
2. **Artigo "solto" na resposta** ("conforme o art. 5º") sem norma na mesma frase — deve herdar a última norma citada antes no texto; sem nenhuma, é ignorado (não vira ❌). → teste em Task 8.
3. **Mensagem enorme colada** (petição inteira) — acima de 20.000 caracteres a API responde 422 com mensagem clara, sem chamar o LLM. → teste em Task 16.
4. **Duas mensagens simultâneas do mesmo usuário** furando o teto de custo — segunda requisição recebe 409 enquanto a primeira processa. → teste em Task 16.
5. **Usuário fecha a aba durante o streaming** — a resposta e o custo continuam sendo gravados (o dinheiro já foi gasto). → teste em Task 16.

---

## File Structure

```
fundamenta/
  backend/
    pyproject.toml  .python-version  alembic.ini
    migrations/env.py  migrations/versions/0001_inicial.py
    src/fundamenta/
      config.py              # Settings (pydantic-settings)
      rotulos.py             # normalização de rótulos de artigo
      apelidos.py            # RefNorma + carregar/resolver apelidos
      data/apelidos.yaml     # ~40 códigos/estatutos → URN
      data/caso_demo.json    # análise pré-gravada do usuário demo
      db.py  models.py       # engine/sessão; modelos SQLAlchemy (schemas app, acervo)
      embeddings.py          # Embedder, SentenceTransformerEmbedder, FakeEmbedder
      ingest/documento.py    # NormaDoc, ler_documento
      ingest/trechos.py      # TrechoDoc, dividir_em_trechos
      ingest/fonte.py        # sparse checkout + listagem por onda
      ingest/pipeline.py     # ingerir_documentos (idempotente)
      ingest/cli.py          # fundamenta-ingest
      citations/extrator.py  # extrair_citacoes
      citations/verificador.py
      retrieval/tipos.py  retrieval/busca.py   # TrechoRecuperado, Acervo
      budget/precos.py  budget/medidor.py
      llm/tipos.py  llm/claude.py  llm/fake.py
      agent/prompts.py  agent/ferramentas.py  agent/agente.py  agent/render.py
      api/app.py  api/deps.py  api/seguranca.py  api/esquemas.py  api/sse.py
      api/servico_mensagens.py
      api/rotas/{auth,casos,mensagens,acervo,uso}.py
      seed.py                # fundamenta-seed
      evals/metricas.py  evals/cli.py          # fundamenta-eval
    evals/recuperacao/perguntas.yaml
    evals/ponta_a_ponta/casos.yaml
    tests/conftest.py  tests/fixtures/acervo/…  tests/unit/…  tests/integration/…
  web/   (Vite React TS; src/api, src/lib, src/components, src/paginas)
  e2e/   (Playwright smoke)
  Dockerfile  docker-compose.yml  .env.example
  .github/workflows/ci.yml
  docs/eval/  README.md
```

---

## Fase 0 — Fundação

### Task 1: Esqueleto do backend, configuração e CI

**Files:**
- Create: `backend/pyproject.toml`, `backend/.python-version`, `backend/src/fundamenta/__init__.py`, `backend/src/fundamenta/config.py`, `backend/tests/unit/test_config.py`, `docker-compose.yml` (só serviço `db` por ora), `.env.example`, `.github/workflows/ci.yml`

**Interfaces:**
- Produces: `fundamenta.config.Settings`, `get_settings() -> Settings` (cacheado com `lru_cache`).

- [ ] **Step 1: Criar o projeto** com `uv init --package` em `backend/`; dependências: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2`, `psycopg[binary]`, `pgvector`, `alembic`, `pydantic-settings`, `pyyaml`, `argon2-cffi`, `pyjwt`, `anthropic`, `sentence-transformers`, `tqdm`; dev: `pytest`, `testcontainers[postgres]`, `httpx`, `ruff`, `pyright`. Scripts: `fundamenta-ingest = fundamenta.ingest.cli:main`, `fundamenta-seed = fundamenta.seed:main`, `fundamenta-eval = fundamenta.evals.cli:main`. Marcador pytest `integration`.
- [ ] **Step 2: Verificar risco do spec (§17)** — `uv run python -c "import torch, sentence_transformers; print(torch.__version__)"`. Esperado: imprime versão. Se falhar no 3.14, trocar `sentence-transformers` por `fastembed` e registrar a troca no commit (Task 6 muda só a implementação interna).
- [ ] **Step 3: Teste falhando** `test_config.py`:

```python
def test_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    s = Settings()
    assert s.llm_model_padrao == "claude-haiku-5-5"
    assert s.llm_model_aprofundado == "claude-sonnet-5-5"
    assert s.llm_effort == "medium"
    assert s.orcamento_total_usd == Decimal("5")
    assert s.orcamento_usuario_usd == Decimal("1")
    assert s.embedding_model == "e5-small"
    assert s.max_rodadas_agente == 8
    assert s.max_chars_mensagem == 20000
    assert s.anthropic_api_key is None
```

- [ ] **Step 4: Implementar `Settings`** com os campos acima + `database_url: str`, `jwt_secret: str`, `anthropic_api_key: str | None`; ler `.env`. Rodar `uv run pytest tests/unit/test_config.py -v` → PASS.
- [ ] **Step 5: `docker-compose.yml`** com serviço `db` (`pgvector/pgvector:pg17`, volume `pgdata`, healthcheck `pg_isready`); `.env.example` com todas as variáveis do spec §12.
- [ ] **Step 6: CI** `.github/workflows/ci.yml`, job `backend`: setup uv + Python 3.14, `uv sync`, `uv run ruff check`, `uv run ruff format --check`, `uv run pyright`, `uv run pytest` (Docker disponível no runner ubuntu para testcontainers).
- [ ] **Step 7: Commit** `chore: esqueleto do backend, configuração e CI`.

---

## Fase 1 — Ingestão

### Task 2: Rótulos e apelidos

**Files:**
- Create: `backend/src/fundamenta/rotulos.py`, `backend/src/fundamenta/apelidos.py`, `backend/src/fundamenta/data/apelidos.yaml`
- Test: `backend/tests/unit/test_rotulos.py`, `backend/tests/unit/test_apelidos.py`

**Interfaces:**
- Produces:
  - `normalizar_artigo(texto: str) -> str` — `"Art. 7º"`→`"art. 7"`, `"art 5o"`→`"art. 5"`, `"Art. 457-A"`→`"art. 457-a"`, `"7"`→`"art. 7"`.
  - `chave_artigo(segmento: str | None, artigo: str) -> str` — `(None, "art. 10")`→`"art. 10"`; `("adct", "art. 10")`→`"adct:art. 10"`.
  - `URN_CF = "urn:lex:br:federal:constituicao:1988-10-05;1988"` (em `rotulos.py`).
  - `@dataclass(frozen=True) RefNorma(urn: str, segmento: str | None, nome: str)`.
  - `normalizar_nome(texto: str) -> str` (casefold, sem acentos, espaços colapsados, sem pontuação final).
  - `carregar_apelidos(caminho: Path | None = None) -> dict[str, RefNorma]` (chave = `normalizar_nome(apelido)`).
  - `nome_curto(urn: str, apelidos: Mapping[str, RefNorma]) -> str | None` — nome da primeira `RefNorma` com essa URN e `segmento is None`.

- [ ] **Step 1: Testes falhando** — `test_rotulos.py` parametrizado com os 4 exemplos de `normalizar_artigo` acima mais `"Art. 1o."`→`"art. 1"`, `"ART. 2º-B"`→`"art. 2-b"`, e os 2 de `chave_artigo`. `test_apelidos.py`:

```python
def test_resolve_codigos_principais():
    ap = carregar_apelidos()
    assert ap[normalizar_nome("CPC")].urn == "urn:lex:br:federal:lei:2015-03-16;13105"
    assert ap[normalizar_nome("Código de Processo Civil")] == ap[normalizar_nome("NCPC")]
    assert ap[normalizar_nome("CLT")].urn == "urn:lex:br:federal:decreto.lei:1943-05-01;5452"
    assert ap[normalizar_nome("CDC")].urn == "urn:lex:br:federal:lei:1990-09-11;8078"
    assert ap[normalizar_nome("Código Civil")].urn == "urn:lex:br:federal:lei:2002-01-10;10406"
    assert ap[normalizar_nome("CF/88")] == RefNorma(URN_CF, None, "CF")
    assert ap[normalizar_nome("ADCT")] == RefNorma(URN_CF, "adct", "ADCT")

def test_todos_os_apelidos_tem_urn_valida():
    for ref in carregar_apelidos().values():
        assert ref.urn.startswith("urn:lex:br:")
```

- [ ] **Step 2: Rodar** `uv run pytest tests/unit/test_rotulos.py tests/unit/test_apelidos.py -v` → FAIL (módulos inexistentes).
- [ ] **Step 3: Implementar** `rotulos.py` e `apelidos.py`. `apelidos.yaml` é uma lista `- {nome: "CPC", urn: "...", segmento: null, apelidos: ["CPC", "NCPC", "Código de Processo Civil", "CPC/2015"]}`. Cobrir ≥ 40 normas: CF, ADCT, CC, CPC, CP (DL 2.848/1940), CPP (DL 3.689/1941), CLT, CDC, CTN (Lei 5.172/1966), ECA (Lei 8.069/1990), Estatuto da Pessoa Idosa (Lei 10.741/2003), Lei de Locações (8.245/1991), LINDB (DL 4.657/1942), Maria da Penha (11.340/2006), LGPD (13.709/2018), Lei de Improbidade (8.429/1992), Lei de Licitações (14.133/2021), Lei de Execução Fiscal (6.830/1980), Lei de Execução Penal (7.210/1984), Lei de Drogas (11.343/2006), Lei dos Juizados (9.099/1995), Juizados Federais (10.259/2001), Lei do Mandado de Segurança (12.016/2009), Lei de Falências (11.101/2005), Lei das S.A. (6.404/1976), Estatuto da OAB (8.906/1994), Lei do Inquilinato = Locações, Código de Trânsito (9.503/1997), Lei Antidrogas = Drogas, Estatuto da Cidade (10.257/2001), Estatuto do Desarmamento (10.826/2003), Lei de Arbitragem (9.307/1996), Lei da Ação Civil Pública (7.347/1985), Marco Civil da Internet (12.965/2014), Lei Anticorrupção (12.846/2013), Lei do Plano de Benefícios (8.213/1991), Lei de Custeio (8.212/1991), Lei do FGTS (8.036/1990), Lei do Trabalho Temporário (6.019/1974), Lei Complementar 123/2006, Estatuto da Pessoa com Deficiência (13.146/2015), Lei de Abuso de Autoridade (13.869/2019), Código Florestal (12.651/2012). **As URNs devem ser copiadas do campo `urn:` dos arquivos reais** em `_fontes/leis` (usar `git -C ../../_fontes/leis grep -l` / `git show`), nunca montadas de cabeça.
- [ ] **Step 4: Rodar** os testes → PASS.
- [ ] **Step 5: Commit** `feat: normalização de rótulos e tabela de apelidos`.

### Task 3: Leitura de documento (cabeçalho YAML)

**Files:**
- Create: `backend/src/fundamenta/ingest/__init__.py`, `backend/src/fundamenta/ingest/documento.py`, fixtures em `backend/tests/fixtures/acervo/` (ver Step 1)
- Test: `backend/tests/unit/test_documento.py`

**Interfaces:**
- Consumes: `URN_CF` (Task 2).
- Produces: `@dataclass(frozen=True) NormaDoc(urn, titulo, tipo, numero: str, data: date | None, ementa: str | None, esfera: Literal["federal","estadual","municipal","jurisprudencia"], uf: str | None, tribunal: str | None, revogada: bool, fonte_url: str, caminho_arquivo: str, corpo: str)`; `class DocumentoInvalido(Exception)`; `ler_documento(caminho: Path, raiz: Path) -> NormaDoc`; `slug(texto: str) -> str`.

- [ ] **Step 1: Criar fixtures** em `tests/fixtures/acervo/`, **mantendo a mesma árvore de pastas do acervo**, recortadas dos arquivos reais (cabeçalho YAML completo + poucos artigos):
  - `constituicao.md` — cabeçalho `#`, notas `>`, Preâmbulo, Título I com art. 1º e art. 5º (caput + 3 incisos), art. 7º (caput + incisos I e XXIX), e `# ATO DAS DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS` com art. 1º e art. 10 (inciso II, b).
  - `federal/decretos-lei/1943/del-5452-1943-05-01.md` — preâmbulo do decreto, art. 1º e 2º do decreto, `### TÍTULO I`, art. 1º a 3º da CLT, art. 17 revogado, art. 391-A, art. 457-A (se existir; senão outro `-A`), art. 482.
  - `federal/leis-ordinarias/2015/lei-13105-2015-03-16.md` — art. 334, 335 (com incisos e §§), 336.
  - `federal/leis-ordinarias/1990/lei-8078-1990-09-11.md` — `### TÍTULO I`, `#### CAPÍTULO I`, art. 1º a 3º; `##### Seção I`, art. 8º.
  - `federal/leis-ordinarias/2017/lei-13467-2017-07-13.md` — art. 1º com redação "passa a vigorar com as seguintes alterações:" seguida de ≥ 3 artigos citados entre aspas (`“Art. 2º …”`), e art. 2º/3º próprios.
  - `federal/leis-ordinarias/2000/lei-sintetica-longa.md` — arquivo **sintético** (cabeçalho válido, `urn: "urn:lex:br:federal:lei:2000-01-01;99999"`) com um art. 1º de ~8.000 caracteres em 6 parágrafos `**§ 1º**`…
  - `jurisprudencia/tst/sumulas/sumula-244.md`, `jurisprudencia/stf/sumulas-vinculantes/sumula-vinculante-13.md`, `jurisprudencia/stf/repercussao-geral/tema-497.md`, `jurisprudencia/stj/repetitivos/tema-1001.md`, `jurisprudencia/tst/orientacoes-jurisprudenciais/oj-sdc-13.md` (arquivos reais completos).
  - `federal/leis-ordinarias/1999/lei-revogada.md` — cabeçalho real de uma lei com `revogada: true`.
- [ ] **Step 2: Testes falhando** (raiz = `tests/fixtures/acervo`):

```python
def test_lei_federal():
    d = ler_documento(RAIZ / "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md", RAIZ)
    assert d.urn == "urn:lex:br:federal:lei:2015-03-16;13105"
    assert (d.tipo, d.numero, d.data, d.esfera) == ("Lei Ordinária", "13105", date(2015, 3, 16), "federal")
    assert d.revogada is False and d.uf is None and d.tribunal is None
    assert d.caminho_arquivo == "federal/leis-ordinarias/2015/lei-13105-2015-03-16.md"
    assert d.corpo.lstrip().startswith("# Lei nº 13.105")

def test_constituicao_sem_cabecalho():
    d = ler_documento(RAIZ / "constituicao.md", RAIZ)
    assert d.urn == URN_CF and d.tipo == "Constituição" and d.data == date(1988, 10, 5)
    assert d.titulo == "Constituição da República Federativa do Brasil de 1988"

def test_jurisprudencia_gera_urn_sintetica():
    d = ler_documento(RAIZ / "jurisprudencia/tst/sumulas/sumula-244.md", RAIZ)
    assert d.urn == "jur:tst:sumula:244" and d.esfera == "jurisprudencia" and d.tribunal == "TST"
    d2 = ler_documento(RAIZ / "jurisprudencia/stf/repercussao-geral/tema-497.md", RAIZ)
    assert d2.urn == "jur:stf:tema-de-repercussao-geral:497" and d2.tribunal == "STF"
    d3 = ler_documento(RAIZ / "jurisprudencia/tst/orientacoes-jurisprudenciais/oj-sdc-13.md", RAIZ)
    assert d3.urn == "jur:tst:orientacao-jurisprudencial:sdc-13"

def test_cabecalho_quebrado(tmp_path):
    (tmp_path / "x.md").write_text("---\ntitulo: [\n---\n# x", encoding="utf-8")
    with pytest.raises(DocumentoInvalido):
        ler_documento(tmp_path / "x.md", tmp_path)
```

- [ ] **Step 3: Rodar** → FAIL.
- [ ] **Step 4: Implementar** `ler_documento`: `yaml.safe_load` do bloco entre `---`; `data:` vazio → `None`; `esfera` pelo primeiro segmento do caminho relativo (`federal`, `estaduais`→`estadual`, `municipais`→`municipal`, `jurisprudencia`); `constituicao.md` (sem cabeçalho) → valores fixos do teste, `fonte_url` = URL do Planalto na nota `> Fonte:`; jurisprudência → `urn = f"jur:{tribunal.lower()}:{slug(tipo)}:{numero.lower()}"`; campos obrigatórios ausentes (`titulo`, `tipo`, `fonte`) → `DocumentoInvalido`. Ler arquivos com `encoding="utf-8"`.
- [ ] **Step 5: Rodar** → PASS. **Step 6: Commit** `feat: leitura de documentos do acervo`.

### Task 4: Divisão em trechos por artigo

**Files:**
- Create: `backend/src/fundamenta/ingest/trechos.py`
- Test: `backend/tests/unit/test_trechos.py`

**Interfaces:**
- Consumes: `NormaDoc`, `ler_documento` (Task 3); `normalizar_artigo`, `chave_artigo` (Task 2).
- Produces: `@dataclass(frozen=True) TrechoDoc(rotulo: str, rotulo_chave: str, parte: int, ordem: int, caminho: str, texto: str, revogado: bool)` com `@property hash -> str` (sha256 hex de `caminho + "\n" + texto`); `dividir_em_trechos(doc: NormaDoc, nome_curto: str | None = None, max_tokens: int = 1500) -> list[TrechoDoc]`.

Regras (as que a assinatura não determina):
- **Início de artigo:** linha que começa com `**Art.` ou `Art.` seguido de número (com `º`, `°`, `o`, sufixo `-A`). Linhas que começam com `“`, `"`, `'` ou `>` **nunca** iniciam artigo (texto citado de outra lei).
- **Segmentos:** se um artigo de número `1` aparece depois de qualquer outro artigo, abre novo segmento. Um segmento iniciado logo após cabeçalho contendo `DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS` chama-se `adct`. O segmento com mais artigos é o principal (sem prefixo); segmentos anteriores a ele chamam-se `preliminar`, posteriores `anexo-1`, `anexo-2`… `rotulo_chave = chave_artigo(segmento, normalizar_artigo(n))`; `rotulo` de exibição: `"Art. 335"`, `"ADCT, Art. 10"`, `"Preliminar, Art. 1"`.
- **Hierarquia:** cabeçalhos Markdown de nível ≥ 2 mantêm uma pilha por nível (o H1 do título é ignorado); se o documento não tiver nenhum, usar linhas (opcionalmente em negrito) iniciadas por `PARTE|LIVRO|TÍTULO|CAPÍTULO|SEÇÃO|SUBSEÇÃO`. `caminho = " › ".join([nome_curto or doc.titulo, *pilha, rotulo])`.
- **Preâmbulo:** texto antes do primeiro artigo vira trecho `rotulo="Preâmbulo"`, `rotulo_chave="preambulo"` (omitido se vazio).
- **Revogado:** corpo do artigo, sem o rótulo, consiste só de `(Revogado …)`/`(Revogada …)` com ou sem itálico.
- **Artigo longo:** tokens ≈ `len(texto) // 4`; acima de `max_tokens`, quebrar em limites de parágrafo (`**§`, `§`, `**Parágrafo único`), cada parte repete o caput; `parte = 0..k`; `rotulo` ganha ` (parte k+1)`; `rotulo_chave` igual em todas.
- **Jurisprudência:** um trecho: `rotulo = doc.titulo`, `rotulo_chave = "integral"`, `caminho = doc.titulo`, texto = corpo sem o H1.
- `ordem` é sequencial no documento, começando em 0.

- [ ] **Step 1: Testes falhando:**

```python
def trechos(rel, **kw):
    return dividir_em_trechos(ler_documento(RAIZ / rel, RAIZ), **kw)

def por_chave(ts): return {(t.rotulo_chave, t.parte): t for t in ts}

def test_cpc_artigo_com_incisos_e_paragrafos():
    t = por_chave(trechos(CPC, nome_curto="CPC"))[("art. 335", 0)]
    assert t.rotulo == "Art. 335" and "III - prevista no art. 231" in t.texto and "§ 2º" in t.texto
    assert t.caminho.startswith("CPC › ") and t.caminho.endswith("› Art. 335") and not t.revogado

def test_clt_segmento_preliminar_e_revogado():
    ts = por_chave(trechos(CLT, nome_curto="CLT"))
    assert "Fica aprovada a Consolidação" in ts[("preliminar:art. 1", 0)].texto
    assert "Esta Consolidação estatui" in ts[("art. 1", 0)].texto
    assert ts[("art. 17", 0)].revogado is True
    assert ("art. 391-a", 0) in ts
    assert "TÍTULO I — INTRODUÇÃO" in ts[("art. 1", 0)].caminho

def test_constituicao_adct():
    ts = por_chave(trechos(CF, nome_curto="CF"))
    assert ("art. 7", 0) in ts and ("adct:art. 10", 0) in ts
    assert ts[("adct:art. 10", 0)].rotulo == "ADCT, Art. 10"
    assert ts[("preambulo", 0)].rotulo == "Preâmbulo"

def test_cdc_hierarquia_completa():
    t = por_chave(trechos(CDC, nome_curto="CDC"))[("art. 8", 0)]
    assert "TÍTULO I" in t.caminho and "CAPÍTULO IV" in t.caminho and "Seção I" in t.caminho

def test_artigos_citados_entre_aspas_nao_abrem_trecho():  # Review Focus 1
    ts = trechos(LEI_13467)
    chaves = [t.rotulo_chave for t in ts if t.parte == 0]
    assert chaves == ["preambulo", "art. 1", "art. 2", "art. 3"]
    assert "“Art. 2º" in por_chave(ts)[("art. 1", 0)].texto

def test_artigo_longo_quebrado_em_partes():
    ts = [t for t in trechos(LONGA) if t.rotulo_chave == "art. 1"]
    assert len(ts) >= 2 and [t.parte for t in ts] == list(range(len(ts)))
    caput = ts[0].texto.split("\n")[0]
    assert all(t.texto.startswith(caput) for t in ts)
    assert all(len(t.texto) // 4 <= 1500 + len(caput) // 4 for t in ts)
    assert ts[1].rotulo == "Art. 1 (parte 2)"

def test_sumula_um_trecho():
    [t] = trechos(SUMULA_244)
    assert (t.rotulo, t.rotulo_chave) == ("Súmula nº 244 do TST", "integral")

def test_hash_estavel_e_ordem():
    a, b = trechos(CPC), trechos(CPC)
    assert [t.hash for t in a] == [t.hash for t in b]
    assert [t.ordem for t in a] == list(range(len(a)))
```

- [ ] **Step 2: Rodar** `uv run pytest tests/unit/test_trechos.py -v` → FAIL.
- [ ] **Step 3: Implementar** `dividir_em_trechos` seguindo as regras acima (parser linha a linha; duas passadas: 1ª identifica artigos e segmentos, 2ª nomeia segmentos e monta trechos).
- [ ] **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: divisão do acervo em trechos por artigo`.

### Task 5: Banco de dados, modelos e migração

**Files:**
- Create: `backend/src/fundamenta/db.py`, `backend/src/fundamenta/models.py`, `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/versions/0001_inicial.py`, `backend/tests/conftest.py`
- Test: `backend/tests/integration/test_schema.py`

**Interfaces:**
- Produces:
  - `criar_engine(url: str) -> Engine`; `fabrica_sessao(engine) -> sessionmaker[Session]`.
  - Modelos (`models.py`), schema `acervo`: `Norma(urn PK str, titulo, tipo, numero, data, ementa, esfera, uf, tribunal, revogada bool, fonte_url, caminho_arquivo)`; `Trecho(id BigInteger PK identity, norma_urn FK→normas ON DELETE CASCADE, rotulo, rotulo_chave, parte int, ordem int, caminho, texto, revogado bool, hash str, tsv TSVECTOR computed)`, `UniqueConstraint(norma_urn, rotulo_chave, parte)`, GIN em `tsv`.
  - Schema `app`: `Usuario(id, email unique, senha_hash, criado_em)`, `Caso(id, usuario_id FK CASCADE, titulo, arquivado bool, criado_em, atualizado_em)`, `Mensagem(id, caso_id FK CASCADE, papel Literal["usuario","assistente"], modo Literal["pergunta","caso"], conteudo JSONB, citacoes JSONB nullable, modelo nullable, tokens_entrada int, tokens_saida int, custo_usd Numeric(10,6), status Literal["ok","erro","incompleto"], criado_em)`, `UsoLLM(id, usuario_id FK SET NULL nullable, mensagem_id FK SET NULL nullable, modelo, tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_escrita, custo_usd Numeric(10,6), criado_em)`.
  - Fixtures pytest (`conftest.py`): `pg_url` (sessão; `PostgresContainer("pgvector/pgvector:pg17")`, roda `alembic upgrade head`), `sessao` (função; transação revertida no fim). Testes de integração marcados `@pytest.mark.integration`; pulados com motivo claro se Docker não estiver disponível.

- [ ] **Step 1: Teste falhando** `test_schema.py`: após `upgrade head`, existem os schemas `app` e `acervo`, a extensão `vector`, a configuração de busca `acervo.pt`; inserir um `Trecho` com `texto="Usucapião especial urbana"` e consultar `tsv @@ websearch_to_tsquery('acervo.pt', 'usucapiao')` retorna 1 linha (sem acento → casa); inserir dois trechos com mesma `(norma_urn, rotulo_chave, parte)` → `IntegrityError`.
- [ ] **Step 2: Rodar** `uv run pytest tests/integration/test_schema.py -v` → FAIL.
- [ ] **Step 3: Implementar** modelos e migração `0001`: `CREATE EXTENSION vector; CREATE EXTENSION unaccent;` schemas; `CREATE TEXT SEARCH CONFIGURATION acervo.pt (COPY = portuguese); ALTER TEXT SEARCH CONFIGURATION acervo.pt ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;` e coluna `tsv tsvector GENERATED ALWAYS AS (to_tsvector('acervo.pt', caminho || ' ' || texto)) STORED`. Tabelas de embedding **não** entram na migração (Task 6).
- [ ] **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: esquema do banco (app e acervo) com migração inicial`.

### Task 6: Embeddings locais

**Files:**
- Create: `backend/src/fundamenta/embeddings.py`
- Test: `backend/tests/unit/test_embeddings.py`, `backend/tests/integration/test_tabela_embedding.py`

**Interfaces:**
- Produces:
  - `class Embedder(Protocol): nome: str; dim: int; def passagens(self, textos: Sequence[str]) -> list[list[float]]: ...; def consulta(self, texto: str) -> list[float]: ...`
  - `SentenceTransformerEmbedder(nome: Literal["e5-small", "bge-m3"])` — `MODELOS = {"e5-small": ("intfloat/multilingual-e5-small", 384, "query: ", "passage: "), "bge-m3": ("BAAI/bge-m3", 1024, "", "")}`; vetores normalizados; carrega o modelo de forma preguiçosa.
  - `FakeEmbedder(dim: int = 64)`, `nome = "fake"` — hashing de tokens (minúsculos, sem acento) em `dim` posições, normalizado; textos que compartilham palavras ficam próximos.
  - `obter_embedder(nome: str) -> Embedder` (`"fake"` → `FakeEmbedder()`).
  - `tabela_embedding(embedder) -> str` → `"acervo.emb_e5_small"`, `"acervo.emb_fake"`…; `garantir_tabela_embedding(sessao, embedder) -> str` cria (se não existir) `(trecho_id bigint PK REFERENCES acervo.trechos(id) ON DELETE CASCADE, vetor vector(dim))` + índice HNSW `vector_cosine_ops`.

- [ ] **Step 1: Testes falhando** — unit: `FakeEmbedder` é determinístico, norma ≈ 1, `cos(consulta("justa causa"), passagens(["dispensa por justa causa"])[0]) > cos(consulta("justa causa"), passagens(["prazo de contestação"])[0])`; `tabela_embedding(FakeEmbedder()) == "acervo.emb_fake"`. Integração: `garantir_tabela_embedding` é idempotente (2 chamadas sem erro) e a tabela aceita vetor de `dim` posições.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS.
- [ ] **Step 5: Verificação manual (não entra no CI):** `uv run python -c "from fundamenta.embeddings import SentenceTransformerEmbedder as E; e=E('e5-small'); print(len(e.consulta('prazo para contestar')))"` → `384`.
- [ ] **Step 6: Commit** `feat: embeddings locais com tabela por modelo`.

### Task 7: Pipeline de ingestão e CLI

**Files:**
- Create: `backend/src/fundamenta/ingest/fonte.py`, `backend/src/fundamenta/ingest/pipeline.py`, `backend/src/fundamenta/ingest/cli.py`
- Test: `backend/tests/unit/test_fonte.py`, `backend/tests/integration/test_pipeline.py`

**Interfaces:**
- Consumes: Tasks 2–6.
- Produces:
  - `PASTAS_ONDA: dict[int, list[str]]` — onda 1 exatamente como spec §3 (`constituicao.md`, `federal/leis-ordinarias`, `federal/leis-complementares`, `federal/decretos-lei`, `jurisprudencia/stf/sumulas`, `jurisprudencia/stf/sumulas-vinculantes`, `jurisprudencia/stf/repercussao-geral`, `jurisprudencia/stj/sumulas`, `jurisprudencia/stj/repetitivos`, `jurisprudencia/tst/sumulas`, `jurisprudencia/tst/orientacoes-jurisprudenciais`, `jurisprudencia/tnu/sumulas`).
  - `preparar_sparse_checkout(repo: Path, onda: int) -> None` — `git -c core.longpaths=true sparse-checkout set --no-cone <pastas>` + `git checkout`.
  - `listar_arquivos(repo: Path, onda: int) -> list[Path]` — `*.md` sob as pastas, ignorando nomes iniciados por `_`, ordenado.
  - `@dataclass RelatorioIngestao(normas: int = 0, trechos_novos: int = 0, trechos_alterados: int = 0, trechos_inalterados: int = 0, trechos_removidos: int = 0, revogados: int = 0, ignoradas_revogadas: int = 0, falhas: int = 0)`.
  - `ingerir_documentos(caminhos: Iterable[Path], raiz: Path, sessao: Session, embedder: Embedder, apelidos: Mapping[str, RefNorma], arquivo_falhas: Path, lote: int = 64) -> RelatorioIngestao`.
  - CLI `fundamenta-ingest --onda N --fonte PATH [--modelo e5-small|bge-m3|fake] [--limite N] [--sem-checkout]`.

Regras: normas de legislação com `revogada: true` são puladas (`ignoradas_revogadas`); jurisprudência sempre entra. Upsert de `Norma`; trechos comparados por `(norma_urn, rotulo_chave, parte)` + `hash` — só os novos/alterados são re-embeddados (texto do embedding: `caminho + "\n" + texto`); trechos que sumiram são apagados. Cada falha (`DocumentoInvalido`, exceção de parsing, chave duplicada no mesmo documento — mantém a primeira) vira uma linha JSON `{arquivo, erro}` em `arquivo_falhas` e a carga continua. Commit por documento. Ao final, avisar (log) apelidos cuja URN não existe em `normas`.

- [ ] **Step 1: Testes falhando** — `test_fonte.py`: `listar_arquivos(RAIZ_FIXTURES, 1)` inclui `constituicao.md` e `jurisprudencia/tst/sumulas/sumula-244.md` e não inclui arquivos iniciados por `_`. `test_pipeline.py` (FakeEmbedder, fixtures):

```python
def test_ingestao_completa_e_idempotente(sessao, tmp_path):
    arqs = listar_arquivos(RAIZ, 1)
    r1 = ingerir_documentos(arqs, RAIZ, sessao, FakeEmbedder(), carregar_apelidos(), tmp_path / "f.jsonl")
    assert r1.ignoradas_revogadas == 1 and r1.falhas == 0 and r1.trechos_novos > 0
    assert sessao.scalar(select(func.count()).select_from(text("acervo.emb_fake"))) == r1.trechos_novos
    r2 = ingerir_documentos(arqs, RAIZ, sessao, FakeEmbedder(), carregar_apelidos(), tmp_path / "f.jsonl")
    assert r2.trechos_novos == 0 and r2.trechos_alterados == 0 and r2.trechos_inalterados == r1.trechos_novos

def test_caminho_usa_nome_curto(sessao, tmp_path): ...  # trecho art. 335 do CPC tem caminho iniciando em "CPC › "

def test_arquivo_quebrado_vai_para_relatorio(sessao, tmp_path):
    # copia fixtures para tmp_path + um .md com YAML inválido → falhas == 1, f.jsonl tem 1 linha com "arquivo"

def test_alteracao_reembedda_so_o_trecho(sessao, tmp_path):
    # ingere, altera o texto do art. 336 na cópia, reingere → trechos_alterados == 1
```

- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar** `fonte.py`, `pipeline.py`, `cli.py` (barra `tqdm`, resumo final impresso). **Step 4: Rodar** → PASS.
- [ ] **Step 5: Verificação real pequena:** `uv run fundamenta-ingest --onda 1 --fonte ../../_fontes/leis --modelo e5-small --limite 200` com o `db` do compose rodando → resumo com `falhas` registradas em `ingest-relatorio.jsonl` e sem exceção.
- [ ] **Step 6: Commit** `feat: pipeline de ingestão idempotente e CLI`.

---

## Fase 2 — Citações e recuperação

### Task 8: Extrator de citações

**Files:**
- Create: `backend/src/fundamenta/citations/__init__.py`, `backend/src/fundamenta/citations/extrator.py`
- Test: `backend/tests/unit/test_extrator.py`

**Interfaces:**
- Consumes: `RefNorma`, `normalizar_nome`, `normalizar_artigo` (Task 2).
- Produces:
  - `@dataclass(frozen=True) RefLei(tipo: Literal["lei","lei complementar","decreto-lei","decreto"], numero: str, ano: int | None)` (numero sem pontos; ano de 2 dígitos → 19xx se > 30, senão 20xx).
  - `@dataclass(frozen=True) RefJuris(tribunal: str, tipo_slug: str, numero: str)` — tipos: `sumula`, `sumula-vinculante`, `tema-de-repercussao-geral`, `tema-repetitivo`, `orientacao-jurisprudencial`.
  - `@dataclass(frozen=True) CitacaoTexto(texto: str, inicio: int, fim: int, norma: RefNorma | RefLei | None, artigo: str | None, juris: RefJuris | None)`.
  - `extrair_citacoes(texto: str, apelidos: Mapping[str, RefNorma]) -> list[CitacaoTexto]`.

Regras: "Tema N do STF" → `tema-de-repercussao-geral`; "Tema N do STJ" → `tema-repetitivo`; "Súmula Vinculante N" → STF `sumula-vinculante`; "OJ N da SDI-1" → TST `orientacao-jurisprudencial`, numero `sdi-1-N` (seguir a convenção do campo `numero` dos arquivos reais — conferir em `_fontes/leis/jurisprudencia/tst/orientacoes-jurisprudenciais`). Artigo sem norma na mesma frase herda a **última norma citada antes** no texto; sem nenhuma → `norma=None`. Incisos/parágrafos são descartados (`"art. 7º, XXIX"` → `artigo="art. 7"`). Ids `[T123]` não são tratados aqui.

- [ ] **Step 1: Testes falhando** — tabela parametrizada (`entrada → (norma.urn|RefLei|None, artigo, juris)`) com ≥ 40 casos, incluindo obrigatoriamente:

| entrada | esperado |
|---|---|
| `art. 335 do CPC` | CPC, `art. 335` |
| `Art. 7º, XXIX, da CF/88` | CF, `art. 7` |
| `arts. 482 da CLT` | CLT, `art. 482` |
| `art. 10, II, b, do ADCT` | CF seg. `adct`, `art. 10` |
| `artigo 391-A da Consolidação das Leis do Trabalho` | CLT, `art. 391-a` |
| `Lei 8.078/90` | `RefLei("lei","8078",1990)`, sem artigo |
| `art. 1º da Lei nº 13.467, de 2017` | `RefLei("lei","13467",2017)`, `art. 1` |
| `LC 123/2006` | `RefLei("lei complementar","123",2006)` |
| `Decreto-Lei 5.452/43` | `RefLei("decreto-lei","5452",1943)` |
| `Súmula 331 do TST` / `Súm. 331/TST` | `RefJuris("TST","sumula","331")` |
| `Súmula Vinculante 13` | `RefJuris("STF","sumula-vinculante","13")` |
| `Tema 497 do STF` | `RefJuris("STF","tema-de-repercussao-geral","497")` |
| `Tema Repetitivo 1001 do STJ` | `RefJuris("STJ","tema-repetitivo","1001")` |

  Mais dois testes de contexto (Review Focus 2):

```python
def test_artigo_solto_herda_ultima_norma():
    cs = extrair_citacoes("Nos termos do CPC, o réu contesta em 15 dias, conforme o art. 335.", AP)
    assert cs[-1].norma.urn == URN_CPC and cs[-1].artigo == "art. 335"

def test_artigo_solto_sem_norma_previa():
    [c] = extrair_citacoes("Conforme o art. 5º, todos são iguais.", AP)
    assert c.norma is None and c.artigo == "art. 5"
```

- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar** (regex compiladas a partir dos apelidos, ordenadas do mais longo para o mais curto). **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: extrator de citações em texto livre`.

### Task 9: Recuperação híbrida (`Acervo`)

**Files:**
- Create: `backend/src/fundamenta/retrieval/__init__.py`, `backend/src/fundamenta/retrieval/tipos.py`, `backend/src/fundamenta/retrieval/busca.py`
- Test: `backend/tests/unit/test_rrf.py`, `backend/tests/integration/test_acervo.py`

**Interfaces:**
- Consumes: modelos (Task 5), `Embedder`/`tabela_embedding` (Task 6), `extrair_citacoes`, `RefLei`, `RefJuris` (Task 8), apelidos (Task 2).
- Produces:
  - `@dataclass(frozen=True) TrechoRecuperado(id: int, norma_urn: str, titulo_norma: str, rotulo: str, rotulo_chave: str, caminho: str, texto: str, revogado: bool, fonte_url: str, tipo_fonte: Literal["legislacao","jurisprudencia"], tribunal: str | None)` — para artigos em partes, `texto` contém todas as partes concatenadas e `id` é o da parte 0.
  - `fundir_rrf(listas: Sequence[Sequence[int]], k: int = 60, limite: int = 8) -> list[int]`.
  - `class Acervo(sessao: Session, embedder: Embedder, apelidos: Mapping[str, RefNorma])` com:
    - `buscar(consulta: str, *, tipo_fonte: Literal["legislacao","jurisprudencia"] | None = None, tribunal: str | None = None, norma_urn: str | None = None, incluir_revogados: bool = False, limite: int = 8, modo: Literal["hibrida","vetorial","textual"] = "hibrida") -> list[TrechoRecuperado]`
    - `ler_artigo(norma: str, artigo: str) -> TrechoRecuperado | None` (norma = apelido ou URN)
    - `trecho(id: int) -> TrechoRecuperado | None`
    - `vizinhos(id: int) -> tuple[TrechoRecuperado | None, TrechoRecuperado | None]` (por `ordem`, parte 0, mesma norma, ignorando preâmbulo)
    - `existe_norma(urn: str) -> bool`; `revogada(urn: str) -> bool`
    - `urn_por_numero(ref: RefLei) -> str | None` (sem ano → a mais recente)
    - `buscar_por_chave(urn: str, rotulo_chave: str) -> TrechoRecuperado | None`

Busca: vetorial top 50 (cosseno na tabela do embedder ativo) + textual top 50 (`websearch_to_tsquery('acervo.pt', consulta)`, ordenado por `ts_rank_cd`), fundidas por `fundir_rrf`; filtros aplicados nas duas. Se `extrair_citacoes(consulta)` resolver um artigo existente, ele entra na posição 0 (sem duplicar).

- [ ] **Step 1: Testes falhando** — unit `test_rrf.py`: `fundir_rrf([[1,2,3],[3,1]], limite=3) == [1,3,2]`; item só numa lista ainda aparece; empate estável pela ordem da primeira lista. Integração `test_acervo.py` (fixture de módulo que ingere as fixtures com `FakeEmbedder`):

```python
def test_textual_sem_acento(acervo):
    assert acervo.buscar("consolidacao estatui normas", modo="textual")[0].rotulo_chave == "art. 1"

def test_citacao_explicita_vem_primeiro(acervo):
    r = acervo.buscar("prazo art. 335 do CPC")
    assert (r[0].norma_urn, r[0].rotulo_chave) == (URN_CPC, "art. 335")

def test_filtros(acervo):
    assert all(t.tipo_fonte == "jurisprudencia" for t in acervo.buscar("gestante", tipo_fonte="jurisprudencia"))
    assert all(not t.revogado for t in acervo.buscar("revogado lei 13.874"))
    assert any(t.revogado for t in acervo.buscar("revogado lei 13.874", incluir_revogados=True))

def test_ler_artigo_por_apelido_e_segmento(acervo):
    assert acervo.ler_artigo("CLT", "482").rotulo == "Art. 482"
    assert acervo.ler_artigo("ADCT", "art. 10").rotulo == "ADCT, Art. 10"
    assert acervo.ler_artigo("CPC", "9999") is None

def test_artigo_em_partes_volta_inteiro(acervo):
    t = acervo.ler_artigo(URN_LONGA, "1")
    assert t.texto.count("§ 6º") == 1 and len(t.texto) > 7000

def test_vizinhos(acervo):
    t = acervo.ler_artigo("CPC", "335")
    ant, prox = acervo.vizinhos(t.id)
    assert (ant.rotulo, prox.rotulo) == ("Art. 334", "Art. 336")

def test_urn_por_numero(acervo):
    assert acervo.urn_por_numero(RefLei("lei", "8078", 1990)) == URN_CDC
    assert acervo.urn_por_numero(RefLei("lei", "8078", None)) == URN_CDC
```

- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: recuperação híbrida com RRF e leitura de artigos`.

### Task 10: Verificador de citações

**Files:**
- Create: `backend/src/fundamenta/citations/verificador.py`
- Test: `backend/tests/unit/test_verificador.py`

**Interfaces:**
- Consumes: `extrair_citacoes`, `CitacaoTexto` (Task 8); `TrechoRecuperado` (Task 9).
- Produces:
  - `Selo = Literal["verificada", "revogada", "fora_do_acervo", "nao_fundamentada"]`
  - `class ResolvedorAcervo(Protocol)` com `existe_norma`, `urn_por_numero`, `buscar_por_chave`, `trecho` (mesmas assinaturas de `Acervo`).
  - `@dataclass(frozen=True) CitacaoVerificada(rotulo: str, selo: Selo, trecho_id: int | None, origem: Literal["id", "texto"])`
  - `@dataclass RelatorioCitacoes(citacoes: list[CitacaoVerificada])` com `contagem -> dict[Selo, int]` e `resumo() -> str` (ex.: `"12 citações · 11 ✅ · 1 ⚠️"`, omitindo selos com zero).
  - `ids_citados(texto: str) -> list[int]` — padrões `[T123]` e `"T123"`, sem repetição, na ordem.
  - `verificar(textos: Sequence[str], ids_recuperados: set[int], resolvedor: ResolvedorAcervo, apelidos: Mapping[str, RefNorma]) -> RelatorioCitacoes`.

Regras (spec §8): id ∉ recuperados → `nao_fundamentada`; id recuperado e revogado → `revogada`; senão `verificada`. Citação em texto: URN via apelido / `urn_por_numero` / `jur:…`; URN não resolvida ou inexistente → `fora_do_acervo`; norma sem artigo → `verificada` (norma existe; `revogada` se a norma é revogada); artigo inexistente → `nao_fundamentada`; artigo revogado → `revogada`; artigo existente e vigente cujo id ∈ recuperados → `verificada`, senão `nao_fundamentada`. `norma=None` → ignorada. Deduplicar por trecho (`trecho_id`) ou por `(urn, artigo)`; quando a mesma fonte aparece por id e por texto, manter a de origem `id`.

- [ ] **Step 1: Testes falhando** com um `ResolvedorFalso` em memória (sem banco): um caso por regra acima (≥ 9 testes) + `resumo()` com `"3 citações · 2 ✅ · 1 ❌"` + deduplicação id/texto.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: verificador determinístico de citações`.

---

## Fase 3 — LLM, custo e agente

### Task 11: Medidor de custo

**Files:**
- Create: `backend/src/fundamenta/budget/__init__.py`, `backend/src/fundamenta/budget/precos.py`, `backend/src/fundamenta/budget/medidor.py`, `backend/src/fundamenta/llm/__init__.py`, `backend/src/fundamenta/llm/tipos.py` (só `UsoTokens` nesta task)
- Test: `backend/tests/unit/test_precos.py`, `backend/tests/integration/test_medidor.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) UsoTokens(entrada: int, saida: int, cache_leitura: int = 0, cache_escrita: int = 0)` em `llm/tipos.py`.
  - `custo(modelo: str, uso: UsoTokens) -> Decimal` (preços do Global Constraints; modelo desconhecido → `ValueError`).
  - `class OrcamentoExcedido(Exception)` com atributo `escopo: Literal["global", "usuario"]`.
  - `@dataclass(frozen=True) ResumoUso(usado_usuario: Decimal, teto_usuario: Decimal, usado_global: Decimal, teto_global: Decimal)`.
  - `class Medidor(sessao: Session, settings: Settings)`: `verificar(usuario_id: int | None) -> None`; `registrar(usuario_id: int | None, mensagem_id: int | None, modelo: str, uso: UsoTokens) -> Decimal`; `resumo(usuario_id: int) -> ResumoUso`. `usuario_id=None` = uso de sistema (avaliações) — conta só no global.

- [ ] **Step 1: Testes falhando:** `custo("claude-haiku-5-5", UsoTokens(1_000_000, 1_000_000)) == Decimal("0.60")`; `custo("claude-sonnet-5-5", UsoTokens(0, 0, cache_leitura=1_000_000)) == Decimal("0.20")`; `custo("claude-sonnet-5-5", UsoTokens(0, 0, cache_escrita=1_000_000)) == Decimal("2.50")`. Integração: registrar até ultrapassar `orcamento_usuario_usd` → `verificar` lança `OrcamentoExcedido(escopo="usuario")`; ultrapassar o total com outro usuário → `escopo="global"`; `resumo` soma corretamente.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: medidor de custo com teto global e por usuário`.

### Task 12: Cliente LLM (Claude + Fake)

**Files:**
- Modify: `backend/src/fundamenta/llm/tipos.py`
- Create: `backend/src/fundamenta/llm/claude.py`, `backend/src/fundamenta/llm/fake.py`, `backend/scripts/smoke_claude.py`
- Test: `backend/tests/unit/test_llm.py`

**Interfaces:**
- Consumes: `UsoTokens` (Task 11).
- Produces (em `llm/tipos.py`):
  - `@dataclass(frozen=True) ChamadaFerramenta(id: str, nome: str, entrada: dict)`
  - `@dataclass(frozen=True) RequisicaoLLM(modelo: str, sistema: str, mensagens: list[dict], ferramentas: list[dict], esquema_saida: dict | None = None, effort: str = "medium", max_tokens: int = 16000, permitir_ferramentas: bool = True)`
  - `@dataclass(frozen=True) RespostaLLM(texto: str, chamadas: list[ChamadaFerramenta], stop_reason: str, uso: UsoTokens, conteudo_bruto: list[dict])` — `conteudo_bruto` é o `content` completo do assistente (inclui blocos de thinking) para reenviar no histórico sem alteração.
  - `class LLMClient(Protocol): def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM: ...`
  - `class RecusaModelo(Exception)`.
  - `llm/claude.py`: `montar_parametros(req: RequisicaoLLM) -> dict`; `class ClaudeClient(api_key: str)` implementando `LLMClient` com `messages.stream(...)`, repassando deltas de texto a `ao_texto`, retornando `RespostaLLM` a partir da mensagem final.
  - `llm/fake.py`: `class FakeLLM(roteiro: list[RespostaLLM])` — devolve os itens em ordem, chama `ao_texto` com o texto em pedaços de 20 caracteres, guarda `requisicoes: list[RequisicaoLLM]`; roteiro esgotado → `AssertionError`.

`montar_parametros` (confirmar formatos no skill `claude-api` antes de escrever): `thinking={"type": "adaptive"}`; `output_config={"effort": req.effort}` mais `"format": {"type": "json_schema", "schema": req.esquema_saida}` quando houver esquema; `system` como bloco de texto com `cache_control` ephemeral; ferramentas com `strict: true` e `cache_control` na última; `tool_choice={"type": "auto"}` ou `{"type": "none"}` quando `permitir_ferramentas=False`; **nunca** `budget_tokens`, `temperature` nem `tool_choice` `any`/`tool`.

- [ ] **Step 1: Testes falhando:** `montar_parametros` — contém `thinking == {"type": "adaptive"}`; sem esquema não há `format`; com esquema há `output_config["format"]["schema"]`; `permitir_ferramentas=False` → `tool_choice == {"type": "none"}`; a última ferramenta tem `cache_control`; não existe a chave `temperature`. `FakeLLM` — repassa o texto em pedaços que, concatenados, formam o original; registra as requisições.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** No `ClaudeClient`, `stop_reason == "refusal"` → `RecusaModelo`; deixar os erros tipados do SDK (`RateLimitError`, `APIStatusError`, `APIConnectionError`) propagarem (o SDK já faz as retentativas).
- [ ] **Step 4: Rodar** → PASS.
- [ ] **Step 5: Smoke real — PEDIR APROVAÇÃO AO USUÁRIO ANTES (custo < US$ 0,001):** `uv run python scripts/smoke_claude.py` (pergunta "Responda só OK" ao Haiku com uma ferramenta inócua) → imprime texto, `stop_reason` e uso.
- [ ] **Step 6: Commit** `feat: cliente LLM (Claude com streaming e Fake para testes)`.

### Task 13: Agente com ferramentas

**Files:**
- Create: `backend/src/fundamenta/agent/__init__.py`, `agent/prompts.py`, `agent/ferramentas.py`, `agent/agente.py`, `agent/render.py`
- Test: `backend/tests/unit/test_ferramentas.py`, `backend/tests/unit/test_agente.py`, `backend/tests/unit/test_render.py`

**Interfaces:**
- Consumes: `Acervo`, `TrechoRecuperado` (Task 9); `LLMClient`, `RequisicaoLLM`, `RespostaLLM`, `ChamadaFerramenta`, `RecusaModelo`, `UsoTokens` (Tasks 11–12); `Settings`.
- Produces:
  - `prompts.py`: `SISTEMA_PERGUNTA: str`, `SISTEMA_CASO: str` (pt-BR, regras do spec §7: decompor o caso em questões; buscar lei e jurisprudência para cada uma; citar **só** ids `T<n>` recebidos das ferramentas, no formato `[T123]`; dizer "não encontrei no acervo" em vez de supor; não inventar números de artigo; caso → preencher o JSON), `ESQUEMA_ANALISE: dict` (JSON Schema exatamente com as chaves do spec §7, `additionalProperties: false` em todos os objetos, todas as chaves `required`; `riscos_e_contrapontos` é lista de `{texto, citacoes}`).
  - `ferramentas.py`: `DEFINICOES: list[dict]` (`buscar_legislacao{consulta, norma?}`, `buscar_jurisprudencia{consulta, tribunal?}` com `tribunal` enum `["STF","STJ","TST","TNU"]`, `ler_artigo{norma, artigo}`; todas `strict: true`); `class ExecutorFerramentas(acervo: Acervo)` com `executar(chamada: ChamadaFerramenta) -> tuple[str, list[TrechoRecuperado], bool]` → `(texto do tool_result, trechos, is_error)`. Formato de cada trecho no resultado: `[T{id}] {caminho} ({"REVOGADO" if revogado else "vigente"})\n{texto[:1200]}`. Nada encontrado → texto `"Nenhum resultado no acervo para esta busca."`. Ferramenta desconhecida ou entrada inválida → `is_error=True`.
  - `agente.py`: `@dataclass ResultadoAgente(texto: str | None, analise: dict | None, trechos: dict[int, TrechoRecuperado], incompleto: bool)`; `class ErroAgente(Exception)`; `class Agente(llm: LLMClient, executor: ExecutorFerramentas, settings: Settings)` com `executar(*, modo: Literal["pergunta","caso"], mensagem: str, historico: list[dict], aprofundado: bool, emitir: Callable[[str, dict], None], antes_de_chamar: Callable[[], None], apos_chamar: Callable[[str, UsoTokens], None]) -> ResultadoAgente`.
  - `render.py`: `analise_para_markdown(analise: dict) -> str` — seções `## Fatos relevantes`, `## Questão 1 — …` (fundamentos e jurisprudência com as citações `[T…]` ao fim de cada afirmação), `## Teses possíveis`, `## Riscos e contrapontos`, `## Informações faltantes`, `## Próximos passos`.

Laço (`executar`): modelo = `aprofundado ? llm_model_aprofundado : llm_model_padrao`; `mensagens = historico + [{"role": "user", "content": mensagem}]`; repetir até `max_rodadas_agente` rodadas: `antes_de_chamar()`, `llm.gerar(...)`, `apos_chamar(modelo, uso)`; se `stop_reason == "tool_use"`: emitir `("status", {"texto": f"buscando: {consulta}"})` por chamada (para `ler_artigo`: `f"lendo: {norma} {artigo}"`), executar todas, emitir `("fonte", {...TrechoRecuperado})` para cada trecho ainda não visto, anexar `{"role": "assistant", "content": conteudo_bruto}` e **uma** mensagem `user` com todos os `tool_result`. Atingido o limite: uma chamada final com `permitir_ferramentas=False` e um bloco de texto `"Limite de buscas atingido. Conclua com o que já foi encontrado."` no último `user`. No modo pergunta, deltas de texto vão para `emitir("delta", {"texto": d})`; no modo caso, não emitir deltas (é JSON) — emitir `("status", {"texto": "redigindo análise"})` antes da chamada final e fazer `json.loads` do texto final; JSON inválido → **uma** nova chamada pedindo só o JSON válido; falhou de novo → `ErroAgente`. `stop_reason == "max_tokens"` → `incompleto=True`. `RecusaModelo` propaga.

- [ ] **Step 1: Testes falhando** (`FakeLLM` + `ExecutorFerramentas` com `Acervo` falso em memória):
  - `test_pergunta_com_uma_busca`: roteiro = [tool_use `buscar_legislacao`, texto final "… [T1]"] → `ResultadoAgente.texto` termina com `[T1]`; eventos em ordem `status`, `fonte`, `delta`…; `apos_chamar` chamado 2 vezes; a 2ª requisição tem exatamente 1 mensagem `user` com `tool_result` após o `assistant`.
  - `test_limite_de_rodadas`: roteiro com 8 tool_use + 1 final → a 9ª requisição tem `permitir_ferramentas=False` e o aviso de limite; nenhuma 10ª.
  - `test_caso_json_valido`: roteiro final com JSON conforme o esquema → `analise["questoes_juridicas"][0]["questao"]` preenchido; nenhum evento `delta`.
  - `test_caso_json_invalido_retenta_uma_vez`: JSON quebrado, depois válido → ok; quebrado duas vezes → `ErroAgente`.
  - `test_orcamento_interrompe`: `antes_de_chamar` lança `OrcamentoExcedido` na 2ª chamada → exceção propaga e o LLM foi chamado 1 vez.
  - `test_max_tokens_marca_incompleto`.
  - `test_ferramentas`: formato `[T{id}] … (vigente)`; texto cortado em 1.200; vazio → mensagem "Nenhum resultado…"; ferramenta desconhecida → `is_error`.
  - `test_render`: `analise_para_markdown` de uma análise mínima contém `## Questão 1 — ` e `[T5]`.
  - `test_esquema`: `ESQUEMA_ANALISE["required"]` tem exatamente as 6 chaves do spec.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: agente com ferramentas de busca e análise estruturada`.

---

## Fase 4 — API

### Task 14: App FastAPI e autenticação

**Files:**
- Create: `backend/src/fundamenta/api/__init__.py`, `api/app.py`, `api/deps.py`, `api/seguranca.py`, `api/esquemas.py`, `api/rotas/__init__.py`, `api/rotas/auth.py`
- Test: `backend/tests/integration/test_auth.py` (fixture `cliente`: `TestClient(create_app(settings))` com `get_sessao` sobrescrito para a sessão de teste)

**Interfaces:**
- Produces:
  - `create_app(settings: Settings | None = None) -> FastAPI` — inclui os routers sob `/api`; serve `static/` (build do web) com fallback SPA para `index.html` se a pasta existir.
  - `seguranca.py`: `hash_senha(s: str) -> str`, `verificar_senha(s: str, h: str) -> bool` (Argon2), `criar_token(usuario_id: int, settings) -> str` (JWT HS256, `exp` 7 dias), `ler_token(token: str, settings) -> int | None`. Cookie `fundamenta_sessao`, `HttpOnly`, `SameSite=Lax`, `Path=/`.
  - `deps.py`: `get_settings_dep`, `get_sessao`, `usuario_atual(...) -> Usuario` (401 se ausente ou inválido).
  - `esquemas.py`: `Credenciais(email: EmailStr, senha: str (min 8))`, `UsuarioOut(id, email)`.
  - Rotas: `POST /api/auth/registrar` → 201 `UsuarioOut` + cookie; `POST /api/auth/login` → 200 + cookie (401 genérico "E-mail ou senha inválidos."); `POST /api/auth/logout` → 204, apaga o cookie; `GET /api/auth/eu` → `UsuarioOut`.

- [ ] **Step 1: Testes falhando:** registrar → 201 e cookie presente; registrar o mesmo e-mail com maiúsculas → 409; senha de 7 caracteres → 422; login com senha errada → 401 com a mensagem genérica; `eu` sem cookie → 401, com cookie → e-mail em minúsculas; logout → `eu` volta a dar 401; senha nunca aparece no banco em texto puro.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: API com autenticação por cookie JWT`.

### Task 15: Casos

**Files:**
- Create: `backend/src/fundamenta/api/rotas/casos.py`
- Modify: `api/esquemas.py`, `api/app.py`
- Test: `backend/tests/integration/test_casos.py`

**Interfaces:**
- Consumes: `usuario_atual` (Task 14).
- Produces: esquemas `CasoIn(titulo: str 1..200)`, `CasoPatch(titulo: str | None, arquivado: bool | None)`, `CasoOut(id, titulo, arquivado, criado_em, atualizado_em)`, `MensagemOut(id, papel, modo, conteudo: dict, citacoes: list[dict] | None, modelo, custo_usd, status, criado_em)`. Rotas: `GET /api/casos?q=&arquivados=false` (ordenado por `atualizado_em` desc), `POST /api/casos` (201), `PATCH /api/casos/{id}`, `DELETE /api/casos/{id}` (204, exclusão física com mensagens em cascata), `GET /api/casos/{id}/mensagens` (ordem cronológica). Caso de outro usuário → **404**.

- [ ] **Step 1: Testes falhando:** CRUD completo; `q` filtra por título sem diferenciar maiúsculas/acentos (`ILIKE` + `unaccent`); arquivados somem da lista padrão e aparecem com `arquivados=true`; **isolamento**: usuário B recebe 404 em GET/PATCH/DELETE/mensagens do caso de A e não o vê na lista; DELETE remove as mensagens do banco.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: CRUD de casos com isolamento por usuário`.

### Task 16: Mensagens via SSE, acervo, uso e seed

**Files:**
- Create: `api/sse.py`, `api/servico_mensagens.py`, `api/rotas/mensagens.py`, `api/rotas/acervo.py`, `api/rotas/uso.py`, `backend/src/fundamenta/seed.py`, `backend/src/fundamenta/data/caso_demo.json`
- Modify: `api/deps.py` (adiciona `get_llm`, `get_acervo`), `api/app.py`
- Test: `backend/tests/integration/test_mensagens.py`, `test_acervo_api.py`, `test_uso.py`, `test_seed.py`

**Interfaces:**
- Consumes: Tasks 9–15.
- Produces:
  - `sse.formatar(evento: str, dados: dict) -> str` → `f"event: {evento}\ndata: {json}\n\n"` (JSON com `ensure_ascii=False`, `Decimal` como string).
  - `deps.get_llm(settings) -> LLMClient | None` (None sem `ANTHROPIC_API_KEY`); `deps.get_acervo(sessao, settings) -> Acervo`. Ambos sobrescrevíveis nos testes (`FakeLLM`, `Acervo` com `FakeEmbedder` sobre as fixtures ingeridas).
  - `POST /api/casos/{id}/mensagens` com corpo `MensagemIn(texto: str, modo: Literal["pergunta","caso"], aprofundado: bool = False)` → `text/event-stream`. Eventos: `status`, `fonte`, `delta`, `analise` (`{"analise": {...}, "markdown": "..."}`), `citacoes` (`{"citacoes": [...], "resumo": "..."}`), `erro` (`{"codigo": "orcamento"|"llm"|"recusa"|"interno", "mensagem": "..."}`), `done` (`{"mensagem_id", "tokens_entrada", "tokens_saida", "custo_usd"}`).
  - `GET /api/acervo/trechos/{id}` → `TrechoRecuperado` + `{"aviso": <texto exato do aviso fixo>}`; `GET /api/acervo/trechos/{id}/vizinhos` → `{"anterior": …|null, "proximo": …|null}`; `GET /api/uso` → `ResumoUso`.
  - `fundamenta-seed`: cria `demo@fundamenta.local` / senha `demo-fundamenta` e o caso "Gestante — contrato de experiência" com uma mensagem do usuário e uma análise do assistente lidas de `caso_demo.json`, em que as citações são escritas como `"{urn}#{rotulo_chave}"` e convertidas para `T{id}` no seed (citação não encontrada → erro "rode fundamenta-ingest antes"). Idempotente. As citações do JSON devem existir nas fixtures (CF art. 7, ADCT art. 10, CLT art. 391-A, Súmula 244 TST, Tema 497 STF).

Fluxo de `servico_mensagens.processar` (gerador síncrono usado por `StreamingResponse`):
1. Validações **antes** de gravar qualquer coisa: caso do usuário (404); `len(texto) > max_chars_mensagem` → 422 `"Mensagem muito longa (máx. 20.000 caracteres)."`; LLM ausente → 503 `"Configure ANTHROPIC_API_KEY para enviar mensagens."`; já existe processamento ativo deste usuário → 409 `"Aguarde a resposta anterior terminar."` (conjunto em memória protegido por `threading.Lock`).
2. Grava a mensagem do usuário; monta `historico` com as mensagens anteriores do caso (assistente: `texto` ou `markdown` da análise).
3. Roda o `Agente` numa **thread de trabalho** com sessão própria, empurrando eventos numa `queue.Queue`; o gerador só lê a fila e formata SSE. `antes_de_chamar` = `medidor.verificar(usuario_id)`; `apos_chamar` = `medidor.registrar(...)`.
4. Ao terminar, a thread roda `verificar(...)` (Task 10) sobre o texto (ou sobre todas as `afirmacao`/`tese`/`texto` + `citacoes` da análise), grava a mensagem do assistente (`status` `ok`/`incompleto`/`erro`, custo somado) e emite `citacoes` e `done`. Erros: `OrcamentoExcedido` → `erro/orcamento` ("Limite de gasto atingido (US$ X de US$ Y)."); erros do SDK `anthropic` → `erro/llm`; `RecusaModelo` → `erro/recusa`; outro → `erro/interno`. A gravação acontece na thread **mesmo que o cliente desconecte**.
5. `finally`: remove o usuário do conjunto de processamentos ativos.

- [ ] **Step 1: Testes falhando** (`FakeLLM` roteirizado):
  - `test_pergunta_fluxo_completo`: eventos na ordem `status` → `fonte` → `delta`+ → `citacoes` → `done`; mensagem do assistente gravada com `citacoes` e `custo_usd > 0`; registro em `uso_llm`.
  - `test_caso_emite_analise_com_markdown`.
  - `test_citacao_inventada_fica_nao_fundamentada`: o texto final cita `[T999999]` → selo `nao_fundamentada`.
  - `test_mensagem_longa_422` (Review Focus 3): 20.001 caracteres → 422 e o `FakeLLM` não recebeu requisição.
  - `test_concorrencia_409` (Review Focus 4): marcar o usuário como ativo (ou `FakeLLM` bloqueado num `threading.Event`) → segunda requisição 409.
  - `test_desconexao_ainda_grava` (Review Focus 5): ler só o primeiro evento e fechar a resposta; depois de liberar a thread, a mensagem do assistente e o `uso_llm` existem.
  - `test_orcamento_estourado`: `orcamento_usuario_usd=0` → evento `erro` com `codigo == "orcamento"`, sem chamada ao LLM.
  - `test_sem_api_key_503`.
  - `test_acervo_api`: trecho com `aviso` exato; vizinhos; trecho inexistente 404; endpoints exigem login.
  - `test_uso`: reflete o custo registrado.
  - `test_seed`: roda duas vezes sem duplicar; o caso demo tem a análise com ids `T…` que existem.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS. **Step 5: Commit** `feat: mensagens com streaming SSE, endpoints do acervo, uso e seed demo`.

---

## Fase 5 — Frontend e empacotamento

### Task 17: Esqueleto do web e autenticação

**Files:**
- Create: `web/` (Vite `react-ts`), `web/src/api/cliente.ts`, `web/src/api/tipos.ts`, `web/src/paginas/Login.tsx`, `web/src/paginas/Cadastro.tsx`, `web/src/App.tsx` (rotas), `web/src/paginas/Login.test.tsx`
- Modify: `.github/workflows/ci.yml` (job `web`: `npm ci`, `npm run lint`, `npm test -- --run`, `npm run build`)

**Interfaces:**
- Consumes: rotas `/api/auth/*` (Task 14).
- Produces: `api/tipos.ts` com tipos espelhando os esquemas Pydantic (`Usuario`, `Caso`, `Mensagem`, `TrechoRecuperado`, `CitacaoVerificada`, `Selo`, `ResumoUso`, `Analise`); `api/cliente.ts` com `requisitar<T>(caminho: string, init?: RequestInit): Promise<T>` (`credentials: "include"`, lança `ErroApi {status, mensagem}` lendo `detail`); hooks TanStack Query `useEu()`, `useLogin()`, `useCadastro()`, `useLogout()`. Proxy do Vite `/api → http://localhost:8000`. Tailwind + shadcn/ui (`button`, `input`, `card`, `badge`, `scroll-area`, `checkbox`, `toggle-group`, `sonner`). Rota protegida: sem sessão → `/login`.

- [ ] **Step 1: Teste falhando** `Login.test.tsx` (Vitest + Testing Library, `fetch` mockado): envio com sucesso navega para `/`; resposta 401 mostra "E-mail ou senha inválidos."; botão desabilitado enquanto envia.
- [ ] **Step 2: Rodar** `npm test -- --run` → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS; `npm run build` → sucesso. **Step 5: Commit** `feat(web): esqueleto, cliente da API e telas de login/cadastro`.

### Task 18: Mesa de trabalho

**Files:**
- Create: `web/src/lib/sse.ts`, `web/src/paginas/Mesa.tsx`, `web/src/components/{ListaCasos,Conversa,MensagemAnalise,MensagemTexto,SeloCitacao,PainelFontes,BarraCusto,AvisoFixo}.tsx`, testes `*.test.tsx`/`sse.test.ts` ao lado
- Consumes: rotas das Tasks 15–16; tipos da Task 17.

**Interfaces:**
- Produces:
  - `lerEventosSSE(resposta: Response): AsyncGenerator<{ evento: string; dados: unknown }>` — tolera eventos partidos entre chunks e vários eventos por chunk.
  - `enviarMensagem(casoId: number, corpo: {texto, modo, aprofundado}, aoEvento: (e) => void, sinal?: AbortSignal): Promise<void>` — trata respostas não-SSE (409/422/503) como `ErroApi`.
  - Layout A do spec §10 (mockup aprovado em `.superpowers/brainstorm/*/content/layout-mesa.html`): casos à esquerda (novo, renomear, arquivar, excluir com confirmação inline — **sem** `window.confirm` —, busca); conversa ao centro (alternância `Pergunta | Analisar caso`, checkbox "Modo aprofundado", linhas de `status` ao vivo, texto em streaming, análise por seções); fontes à direita (lista dos trechos recebidos via `fonte`; clicar numa fonte ou num selo abre o texto completo, o caminho, o selo de vigência, o link "fonte oficial ↗" e os botões anterior/próximo); `BarraCusto` com `US$ {usado} / {teto}` atualizada após `done`; `AvisoFixo` sempre visível com o texto exato do Global Constraints.
  - `SeloCitacao({selo, rotulo, onClick})`: rótulos `✓` verificada, `⚠ revogada`, `? fora do acervo`, `✗ não fundamentada`, com cores distintas e `aria-label` descritivo.
  - Marcadores `[T123]` no texto/análise viram `SeloCitacao` clicáveis (usando o relatório de `citacoes` para o selo; enquanto não chega, neutro).
  - Botão "Copiar análise (.md)" copia o `markdown` do evento `analise`.

- [ ] **Step 1: Testes falhando:**
  - `sse.test.ts`: stream com `"event: delta\ndata: {\"texto\":\"Ol"` + `"á\"}\n\nevent: done\ndata: {}\n\n"` → dois eventos, o primeiro com `texto === "Olá"`.
  - `SeloCitacao.test.tsx`: os 4 selos renderizam o rótulo e o `aria-label` corretos.
  - `MensagemAnalise.test.tsx`: dada uma análise com 1 questão e citações `T1`,`T2` + relatório (1 verificada, 1 revogada) → mostra "Questão 1", o resumo "2 citações · 1 ✅ · 1 ⚠️" e clicar em `T2` chama `onAbrirFonte(2)`.
  - `Conversa.test.tsx`: eventos simulados `status`→`delta`→`done` exibem a linha de status, o texto e depois o custo; evento `erro` com `orcamento` mostra a mensagem do servidor.
  - `PainelFontes.test.tsx`: abre o trecho, mostra o link oficial e navega para o próximo.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS; `npm run build` ok. **Step 5: Commit** `feat(web): mesa de trabalho com conversa, análise, selos e painel de fontes`.

### Task 19: Docker, smoke E2E e README de execução

**Files:**
- Create: `Dockerfile`, `.dockerignore`, `e2e/package.json`, `e2e/smoke.spec.ts`, `e2e/playwright.config.ts`
- Modify: `docker-compose.yml`, `.github/workflows/ci.yml` (job `e2e`), `README.md` (seção "Como rodar")

**Interfaces:**
- Consumes: tudo acima.
- Produces: imagem multi-stage (`node:22` gera `web/dist` → `python:3.14-slim` com `uv sync --frozen --no-dev`, copia `dist` para `backend/static`); serviço `app` no compose (`depends_on: db` saudável; comando `alembic upgrade head && uvicorn fundamenta.api.app:create_app --factory --host 0.0.0.0 --port 8000`; `env_file: .env`; volume `hf-cache` para os modelos de embedding; volume somente-leitura opcional `../_fontes/leis:/acervo:ro`). Comandos documentados: `docker compose run --rm app fundamenta-ingest --onda 1 --fonte /acervo`, `docker compose run --rm app fundamenta-seed`.

- [ ] **Step 1: Teste E2E falhando** `smoke.spec.ts`: abrir `/` → redireciona para `/login`; entrar com o usuário demo; o caso "Gestante — contrato de experiência" aparece; abri-lo mostra "Questão 1" e o aviso fixo; clicar no primeiro selo abre o painel de fontes com o link "fonte oficial".
- [ ] **Step 2: Subir o ambiente do smoke** com `EMBEDDING_MODEL=fake`: `docker compose up -d --build`, `docker compose run --rm -v ./backend/tests/fixtures/acervo:/acervo:ro app fundamenta-ingest --onda 1 --fonte /acervo --modelo fake --sem-checkout`, `docker compose run --rm app fundamenta-seed`; rodar `npx playwright test` → FAIL antes de corrigir o que faltar, PASS ao final.
- [ ] **Step 3: CI** — job `e2e` repete o Step 2 e roda o Playwright (sem `ANTHROPIC_API_KEY`).
- [ ] **Step 4: README "Como rodar"** — pré-requisitos, `.env`, clone do acervo em `../_fontes/leis`, ingestão (tempo estimado), seed, `docker compose up`, `http://localhost:8000`, login demo, aviso de LGPD (spec §11) e de custo.
- [ ] **Step 5: Commit** `feat: empacotamento Docker, smoke E2E e instruções de execução`.

---

## Fase 6 — Avaliação e publicação

### Task 20: Avaliação de recuperação

**Files:**
- Create: `backend/src/fundamenta/evals/__init__.py`, `evals/metricas.py`, `evals/recuperacao.py`, `evals/cli.py`, `backend/evals/recuperacao/perguntas.yaml`
- Test: `backend/tests/unit/test_metricas.py`

**Interfaces:**
- Consumes: `Acervo.buscar(..., modo=…)` (Task 9), `obter_embedder` (Task 6).
- Produces: `recall_em_k(recuperados: Sequence[str], alvos: set[str], k: int) -> float` (fração dos alvos presentes no top k); `rr(recuperados, alvos) -> float` (1/posição do primeiro alvo, 0 se nenhum); `avaliar_recuperacao(acervo, perguntas, modos) -> dict[str, dict[str, float]]`; CLI `fundamenta-eval recuperacao --modelo e5-small|bge-m3 --modos hibrida,vetorial,textual` → grava `docs/eval/recuperacao-{modelo}-{data}.md` com a tabela recall@8 / MRR por modo. Identificador de alvo: `"{urn}#{rotulo_chave}"`.

- [ ] **Step 1: Testes falhando:** `recall_em_k(["a","b","c"], {"c","z"}, 2) == 0.0`; `== 0.5` com `k=3`; `rr(["x","a"], {"a"}) == 0.5`; `rr([], {"a"}) == 0`.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar** métricas, avaliação e CLI. **Step 4: Rodar** → PASS.
- [ ] **Step 5: Rascunhar `perguntas.yaml`** — 60 itens `{id, pergunta, alvos: ["urn#chave", …], area}` distribuídos em civil, processo civil, trabalho, consumidor, penal, processo penal, tributário, constitucional, família/ECA e previdenciário; ≥ 15 escritas em linguagem leiga (relato de fato). Cada alvo conferido com `Acervo.buscar_por_chave` após a ingestão real.
- [ ] **Step 6: PARAR — pedir ao usuário que revise `perguntas.yaml`.** Aplicar as correções.
- [ ] **Step 7: Rodar** com o acervo real da onda 1 (`e5-small`, 3 modos) → relatório gerado. Rodar `bge-m3` só se o usuário aceitar o tempo de reembedding (estimativa: várias horas em CPU) — `fundamenta-ingest --modelo bge-m3` cria a tabela `emb_bge_m3` sem reprocessar o texto.
- [ ] **Step 8: Commit** `feat: avaliação de recuperação (recall@8 e MRR)` incluindo os relatórios.

### Task 21: Avaliação de ponta a ponta

**Files:**
- Create: `evals/ponta_a_ponta.py`, `backend/evals/ponta_a_ponta/casos.yaml`, `agent/prompts.py` (acrescenta `SISTEMA_JUIZ`)
- Modify: `evals/cli.py`, `evals/metricas.py`
- Test: `backend/tests/unit/test_ponta_a_ponta.py`

**Interfaces:**
- Consumes: `Agente` (Task 13), `verificar` (Task 10), `Medidor` (Task 11, `usuario_id=None`), `ClaudeClient` (Task 12).
- Produces: `casos.yaml` com 20 perguntas + 5 casos `{id, modo, texto, citacoes_esperadas: ["urn#chave"], fora_do_acervo: bool}` (≥ 2 itens fora do acervo, ex.: lei estadual ou municipal); `avaliar_ponta_a_ponta(itens, agente, acervo, juiz: LLMClient | None, amostra_juiz: int = 30) -> RelatorioE2E` com `pct_verificadas`, `pct_esperadas_presentes`, `acerto_fora_do_acervo`, `pct_sustentadas` (juiz Haiku, saída `{"sustenta": bool, "motivo": str}` via esquema), `custo_usd`; CLI `fundamenta-eval ponta-a-ponta [--modelo …] [--sem-juiz] [--estimar]` — `--estimar` imprime o custo previsto (itens × ~US$ 0,005 Haiku / ~US$ 0,09 Sonnet + juiz) **sem chamar a API**; relatório em `docs/eval/ponta-a-ponta-{modelo}-{data}.md`.

- [ ] **Step 1: Testes falhando** com `FakeLLM` (agente e juiz): as métricas batem com um roteiro conhecido (ex.: 3 citações, 2 verificadas → `pct_verificadas == 2/3`); `fora_do_acervo` acerta quando a resposta contém "não encontrei no acervo"; `--estimar` não instancia `ClaudeClient`.
- [ ] **Step 2: Rodar** → FAIL. **Step 3: Implementar.** **Step 4: Rodar** → PASS.
- [ ] **Step 5: PARAR — mostrar ao usuário o `--estimar` e o saldo do medidor; rodar com Haiku só após aprovação explícita.** Rodada Sonnet (~US$ 2,50) só se o usuário pedir.
- [ ] **Step 6: Commit** `feat: avaliação de ponta a ponta com verificador e juiz` incluindo os relatórios.

### Task 22: Ingestão real, README de portfólio e verificação final

**Files:**
- Modify: `README.md`, `docs/eval/`

- [ ] **Step 1: Ingestão completa da onda 1** (`e5-small`), em segundo plano; registrar no README a contagem de normas/trechos, as falhas e o tempo.
- [ ] **Step 2: README de portfólio** — o problema; GIF/vídeo da análise do caso demo (gravado pelo usuário); diagrama de arquitetura do spec §4; como o verificador de citações funciona; tabelas de avaliação (Tasks 20–21) com o custo real gasto; decisões e trade-offs (Haiku × Sonnet, e5 × bge-m3, busca híbrida); limitações (spec §8 e §17); próximas etapas (spec §18); créditos e licença do acervo `ctresb/leis` (MIT).
- [ ] **Step 3: Verificação final** — `uv run ruff check && uv run pyright && uv run pytest` no backend; `npm run lint && npm test -- --run && npm run build` no web; `docker compose up --build` + smoke Playwright verde; `GET /api/uso` ≤ US$ 5.
- [ ] **Step 4: Commit** `docs: README de portfólio com avaliações e resultados`.
