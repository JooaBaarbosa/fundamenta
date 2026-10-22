# Fundamenta — design (v1)

- **Data:** 2026-10-22
- **Status:** aprovado em brainstorming; aguardando revisão da spec escrita
- **Autor:** JooaBaarbosa (com Claude)

## 1. Objetivo

Assistente de IA para advogados brasileiros que, a partir do relato de um caso, entrega uma
**fundamentação jurídica estruturada com citações verificáveis** (lei + jurisprudência), e
responde perguntas pontuais com citação. Toda citação é conferida contra o acervo antes de ser
exibida.

Duplo propósito:

1. **Portfólio de AI Engineer** — um recrutador entende em 5 minutos (vídeo/GIF + README); um
   revisor técnico vê engenharia de produção (RAG híbrido, agente com ferramentas, verificador
   determinístico, avaliações medidas, testes, CI).
2. **Base para produto** — arquitetura multiusuário (login, casos por usuário) que pode evoluir
   para hospedagem pública sem reescrita.

Critérios de sucesso da v1:

- Analisar um caso de qualquer área usando legislação federal vigente + jurisprudência vinculante,
  com ≥ 90% das citações da resposta marcadas como verificadas na avaliação de ponta a ponta.
- Recall@8 ≥ 0,8 na avaliação de recuperação (meta inicial; o número real vai para o README).
- `docker compose up` sobe tudo localmente; usuário demo com um caso pronto, sem gastar API.
- Gasto total com LLM ≤ **US$ 5** (desenvolvimento + avaliações + demo), garantido por teto
  configurável que bloqueia chamadas.

## 2. Restrições

- Python 3.14 (`requires-python = ">=3.14,<3.15"`, `.python-version` = `3.14.8`) no backend;
  React + TypeScript no frontend.
- Execução **somente local** (Docker Compose). Sem hospedagem na v1.
- Orçamento de LLM: **US$ 5 no total**. Embeddings **locais** (custo zero).
- O acervo **não** é versionado no repositório do projeto.

## 3. Fonte de dados

Repositório [`ctresb/leis`](https://github.com/ctresb/leis) (licença MIT): ~1,22 milhão de
arquivos Markdown (3,8 GB), cada um com cabeçalho YAML (`titulo`, `tipo`, `numero`, `data`,
`ementa`, `situacao`, `revogada`, `versao_texto`, `urn`, `fonte`, `tribunal` …) e corpo com
artigos marcados como `**Art. N.**`.

Fatos observados que guiam o design:

- Textos federais "compilados (texto vigente)" — ex.: CPC (`federal/leis-ordinarias/2015/lei-13105-2015-03-16.md`,
  ~618 KB, 1.073 marcadores `**Art.`) e CLT (`federal/decretos-lei/1943/del-5452-1943-05-01.md`).
- Artigo revogado aparece como `**Art. 17.** *(Revogado pela Lei nº 13.874, de 20/9/2019)*`.
- Artigos com sufixo (`Art. 457-A`) e ordinais (`1º`, `1o`) existem.
- Jurisprudência: um arquivo por súmula/tema (`jurisprudencia/<tribunal>/<tipo>/`), com seções
  como `## Questão`, `## Tese`; súmulas antigas em CAIXA ALTA.
- O checkout completo falha no Windows (caminhos/nomes). A ingestão usa **sparse checkout** só
  das pastas necessárias.
- O texto é conversão automática/OCR e **não substitui o Diário Oficial** — aviso fixo no app.

Clone local de referência: `claude-projetos/_fontes/leis` (fora do repositório do projeto).

### Ondas de ingestão

| Onda | Conteúdo | Status |
|---|---|---|
| 1 | `constituicao.md`; `federal/leis-ordinarias`, `federal/leis-complementares`, `federal/decretos-lei` com `revogada: false`; jurisprudência: STF (`sumulas`, `sumulas-vinculantes`, `repercussao-geral`), STJ (`sumulas`, `repetitivos`), TST (`sumulas`, `orientacoes-jurisprudenciais`), TNU (`sumulas`) | **v1** |
| 2 | decretos federais e `reguladores/` | próxima etapa |
| 3 | `estaduais/` e `municipais/` (com filtro por UF) | próxima etapa |

Adicionar ondas = acrescentar pastas na configuração da ingestão, sem mudar código.

## 4. Arquitetura

```
┌─────────────── Docker Compose (local) ───────────────┐
│  api (FastAPI) — serve também o build do web          │
│   • auth • casos/mensagens • SSE • agente             │
│   • verificador de citações • medidor de custo        │
│        │                         │                    │
│        ▼                         ▼                    │
│  db (Postgres 17 + pgvector)   Claude API             │
│   schema app    (usuários, casos…)  (Haiku 5.5 padrão,│
│   schema acervo (normas, trechos)    Sonnet 5.5 opc.) │
│        ▲                                              │
│  ingest (CLI, sob demanda) ← _fontes/leis (sparse)    │
└───────────────────────────────────────────────────────┘
```

### Unidades

| Unidade | Responsabilidade | Depende de |
|---|---|---|
| `fundamenta.ingest` | ler Markdown, parsear YAML, dividir em trechos, gerar embeddings, upsert | db, modelo de embeddings |
| `fundamenta.retrieval` | `buscar(consulta, filtros)` híbrido; `ler_artigo(norma, artigo)`; vizinhos | db |
| `fundamenta.llm` | interface `LLMClient` + `ClaudeClient` + `FakeLLM` (roteirizado, para testes) | SDK `anthropic` |
| `fundamenta.agent` | laço de ferramentas; monta resposta (pergunta) ou análise estruturada (caso) | retrieval, llm |
| `fundamenta.citations` | extrair, resolver e classificar citações (determinístico) | retrieval |
| `fundamenta.budget` | registrar tokens/custo por chamada; bloquear acima do teto | db |
| `fundamenta.api` | auth, CRUD de casos, streaming SSE, endpoints do acervo | todos acima |
| `web/` | interface (layout de três colunas) | api |

## 5. Ingestão e índice

### Divisão em trechos

- **Legislação:** um trecho por **artigo** (caput + incisos + alíneas + parágrafos). O parser
  reconhece `**Art. N.**`, `Art. N-A`, `Art. Nº`/`No`. Texto antes do primeiro artigo (epígrafe,
  ementa, preâmbulo) vira trecho `rotulo = "preambulo"`.
- Artigo com mais de ~1.500 tokens é quebrado nos limites de parágrafo; cada parte repete o caput
  e recebe rótulo `art. N (parte k)`. Todas as partes compartilham a chave lógica `art. N` para
  `ler_artigo`.
- **Contexto hierárquico:** o parser acompanha linhas de PARTE/LIVRO/TÍTULO/CAPÍTULO/SEÇÃO e gera
  `caminho`, ex.: `CPC (Lei 13.105/2015) › Livro I › Título I › Capítulo VI › Art. 335`. O
  `caminho` é prefixado ao texto para embedding e busca textual.
- **Revogado:** artigo cujo corpo é só nota `(Revogado …)` recebe `revogado = true`; é gravado,
  mas excluído da busca por padrão.
- **Jurisprudência:** um trecho por documento (enunciado/tese/questão).

### Tabela de apelidos

Arquivo curado `fundamenta/data/apelidos.yaml` mapeando nomes populares → URN (~40 códigos e
estatutos: CF, ADCT, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA, Estatuto do Idoso, Lei de Locações,
LINDB, Lei Maria da Penha, LGPD …), incluindo variações (`NCPC`, `CF/88`, `Código Civil`).
Usada pelo verificador, por `ler_artigo` e para enriquecer a busca textual.

### Esquema (`acervo`)

- `normas(urn PK, titulo, tipo, numero, data, ementa, esfera, uf, tribunal, revogada, fonte_url, caminho_arquivo)`
- `trechos(id PK, norma_urn FK, rotulo, rotulo_chave, parte, ordem, caminho, texto, revogado, hash, tsv)`
  - `tsv` gerado com a configuração `acervo.pt` (português + `unaccent`).
  - índice único `(norma_urn, rotulo_chave, parte)` — `rotulo_chave` inclui o segmento quando a numeração reinicia (ex.: `adct:art. 10`, `preliminar:art. 1` no decreto que aprova a CLT); GIN em `tsv`.
- Embeddings em **tabela por modelo**, para permitir comparar modelos sem reingestão do texto:
  `emb_<modelo>(trecho_id PK FK, vetor vector(N))` com índice HNSW (cosseno). O modelo ativo vem
  da configuração `EMBEDDING_MODEL`.

### Execução

- CLI: `fundamenta-ingest --onda 1 --fonte ../_fontes/leis [--modelo e5-small] [--limite N]`.
- Faz/atualiza o sparse checkout das pastas da onda.
- Idempotente por `hash` do texto do trecho: só reprocessa o que mudou.
- Falhas de parsing vão para `ingest-relatorio.jsonl` sem interromper a carga; resumo ao final
  (normas, trechos, revogados, falhas, tempo).
- Embeddings locais via `sentence-transformers`, em lotes, na CPU. Modelo inicial
  `intfloat/multilingual-e5-small` (384 dims; prefixos `query:`/`passage:`); alternativa
  medida: `BAAI/bge-m3` (1024 dims).

## 6. Recuperação

- `buscar(consulta, filtros)`: busca vetorial (top 50) + busca textual `websearch_to_tsquery('portuguese', …)`
  (top 50), combinadas por **Reciprocal Rank Fusion** (k = 60); retorna top 8.
- Filtros: `tipo_fonte` (legislação/jurisprudência), `tribunal`, `norma_urn`, `incluir_revogados`
  (padrão `false`).
- Se a consulta contém citação explícita reconhecida pelo extrator (ex.: "art. 482 CLT"), o trecho
  correspondente é injetado em primeiro lugar.
- `ler_artigo(norma, artigo)`: aceita apelido ou URN; normaliza o rótulo (`7º` → `art. 7`);
  retorna texto completo (todas as partes), `caminho`, vigência, `fonte_url`.
- `vizinhos(trecho_id)`: artigo anterior/seguinte na mesma norma (para o painel de fontes).

## 7. Agente

### Modos (escolhidos explicitamente na interface, sem roteador LLM)

- **Pergunta:** resposta curta em Markdown com citações `[T<id>]`.
- **Analisar caso:** saída estruturada (structured outputs, `output_config.format`) com o esquema:

```json
{
  "fatos_relevantes": ["..."],
  "questoes_juridicas": [
    {
      "questao": "...",
      "fundamentos": [{"afirmacao": "...", "citacoes": ["T123"]}],
      "jurisprudencia": [{"tese": "...", "citacoes": ["T456"]}]
    }
  ],
  "teses_possiveis": ["..."],
  "riscos_e_contrapontos": [{"texto": "...", "citacoes": ["T789"]}],
  "informacoes_faltantes": ["..."],
  "proximos_passos": ["..."]
}
```

### Ferramentas

| Ferramenta | Entrada | Saída |
|---|---|---|
| `buscar_legislacao` | `consulta`, `norma?` | até 8 trechos: `id`, `rotulo`, `caminho`, texto (truncado), vigência |
| `buscar_jurisprudencia` | `consulta`, `tribunal?` | até 8 súmulas/teses com `id` |
| `ler_artigo` | `norma` (apelido/URN), `artigo` | texto integral + vigência + `id` |

Todas com `strict: true`.

### Laço

- Laço próprio sobre `messages.stream` do SDK `anthropic` (em vez do tool runner, para emitir eventos SSE a cada busca e permitir o `FakeLLM` nos testes), `tool_choice: auto`, no máximo **8 rodadas**; se o limite for
  atingido, o agente é instruído a concluir com o que tem.
- Modelos: `claude-haiku-5-5` (padrão) e `claude-sonnet-5-5` (checkbox "modo aprofundado"), com
  `thinking: {type: "adaptive"}` e `effort` configurável.
- Prompt de sistema em português: decompor o caso em questões; buscar lei e jurisprudência para
  cada uma; **citar apenas `id`s recebidos de ferramentas**; declarar "não encontrei no acervo"
  em vez de supor; não inventar números de artigo.
- Prompt caching no prefixo estável (ferramentas + sistema).
- Histórico do caso (mensagens anteriores + última análise resumida) entra como contexto para
  perguntas de acompanhamento.

## 8. Verificador de citações

Determinístico, sem chamada a LLM, executado após cada resposta.

1. **Citações por id (`T<id>`):** devem ter sido retornadas por uma ferramenta nesta execução;
   caso contrário → ❌ *não fundamentada*.
2. **Citações em texto livre:** extrator por regex (ex.: "art. 7º, XXIX, da CF", "Súmula 331 do
   TST", "Lei 8.078/90", "Tema 497 do STF") → resolução via `apelidos.yaml` + índice
   `(norma, rotulo_chave)`.
3. **Selos:**
   - ✅ **verificada** — existe, vigente e foi lida pelo agente;
   - ⚠️ **revogada** — existe, marcada como revogada;
   - ❓ **fora do acervo** — norma não indexada (ex.: onda ainda não carregada);
   - ❌ **não fundamentada** — id não recuperado, ou citação inexistente em norma indexada.
4. Resumo por resposta: `12 citações · 11 ✅ · 1 ⚠️`.

Limitação assumida: a v1 verifica **existência e vigência**, não se o trecho sustenta a
afirmação. Essa checagem semântica só existe na avaliação offline (juiz LLM em amostra).

## 9. API

| Método | Rota | Descrição |
|---|---|---|
| POST | `/api/auth/registrar` | cria usuário |
| POST | `/api/auth/login` / `/api/auth/logout` | define/remove cookie JWT |
| GET | `/api/auth/eu` | usuário atual |
| GET/POST | `/api/casos` | listar / criar |
| PATCH/DELETE | `/api/casos/{id}` | renomear, arquivar / excluir (exclusão física) |
| GET | `/api/casos/{id}/mensagens` | histórico |
| POST | `/api/casos/{id}/mensagens` | envia mensagem (`modo`, `aprofundado`) → **SSE** |
| GET | `/api/acervo/trechos/{id}` | trecho completo |
| GET | `/api/acervo/trechos/{id}/vizinhos` | anterior/seguinte |
| GET | `/api/uso` | custo acumulado do usuário e global vs teto |

Eventos SSE: `status` (ex.: "buscando: estabilidade gestante"), `fonte` (trecho recuperado),
`delta` (texto), `analise` (JSON final do modo caso), `citacoes` (selos), `erro`, `done`
(tokens, custo).

## 10. Interface (layout A — três colunas)

- **Login/cadastro** (e-mail + senha).
- **Coluna esquerda — casos:** novo, renomear, arquivar, excluir, buscar por título.
- **Centro — conversa:** alternância `Pergunta | Analisar caso`, checkbox "modo aprofundado";
  progresso das buscas ao vivo; análise renderizada por seções com selos de citação; botão
  "Copiar análise (.md)".
- **Direita — fontes:** trechos usados na resposta; clique abre artigo completo com `caminho`,
  selo de vigência, link oficial e navegação anterior/seguinte.
- **Barra superior:** custo `US$ usado / teto`.
- Aviso fixo: "Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a
  fonte oficial e o Diário Oficial."
- Stack: React + TypeScript + Vite, Tailwind + shadcn/ui, TanStack Query, SSE via `fetch`
  streaming. Build servido pelo FastAPI.

Mockup aprovado: `.superpowers/brainstorm/*/content/layout-mesa.html` (opção A).

## 11. Dados da aplicação e segurança

- Schema `app`: `usuarios(id, email unique, senha_hash, criado_em)`,
  `casos(id, usuario_id, titulo, arquivado, criado_em, atualizado_em)`,
  `mensagens(id, caso_id, papel, modo, conteudo jsonb, citacoes jsonb, modelo, tokens_entrada, tokens_saida, custo_usd, criado_em)`,
  `uso_llm(id, usuario_id, mensagem_id, modelo, tokens_entrada, tokens_saida, tokens_cache, custo_usd, criado_em)`.
- Senhas com **Argon2**; sessão por **JWT em cookie HttpOnly**, `SameSite=Lax`, expiração 7 dias.
- Todas as consultas de casos/mensagens filtradas por `usuario_id` (teste de isolamento obrigatório).
- Migrações com **Alembic**; schemas `app` e `acervo` reconstruíveis de forma independente.
- **LGPD:** README informa que o relato é enviado à API da Anthropic; exclusão de caso é física.
- Seed: usuário demo + um caso com análise pré-gravada (zero custo para quem clona).

## 12. Configuração e custo

Variáveis (pydantic-settings): `DATABASE_URL`, `ANTHROPIC_API_KEY`, `JWT_SECRET`,
`LLM_MODEL_PADRAO=claude-haiku-5-5`, `LLM_MODEL_APROFUNDADO=claude-sonnet-5-5`,
`LLM_EFFORT=medium`, `ORCAMENTO_TOTAL_USD=5`, `ORCAMENTO_USUARIO_USD=1`,
`EMBEDDING_MODEL=e5-small`.

- Tabela de preços por modelo no código (Haiku 5.5: US$ 0,10 / 0,50 por MTok; Sonnet 5.5:
  US$ 2 / 10), usada pelo medidor a partir de `response.usage`.
- Antes de cada chamada: se gasto global ≥ teto ou do usuário ≥ teto do usuário → erro amigável,
  sem chamar a API.
- Sem `ANTHROPIC_API_KEY`, o app sobe normalmente (navegação, caso demo, acervo) e só o envio de
  mensagens é desabilitado com explicação.

## 13. Tratamento de erros

- Erros 429/5xx/conexão: retentativas do SDK; depois disso, evento SSE `erro` e a mensagem do
  usuário permanece salva para reenvio.
- `stop_reason == "refusal"`: mensagem explicativa ao usuário.
- `max_tokens` atingido no modo caso: resposta marcada como incompleta; JSON inválido → uma
  retentativa, depois erro.
- Ingestão: falhas por arquivo registradas em relatório; nunca abortam a carga.

## 14. Testes

- **Unitários (pytest):** parser/chunker com fixtures reais (CPC art. 335; CLT art. 17 revogado;
  artigo com sufixo `-A`; súmula; tema de repercussão geral; caminho hierárquico); apelidos;
  extrator de citações (tabela com ~40 variações); verificador (4 selos); medidor de custo.
- **Integração:** Postgres + pgvector real (serviço do Compose/testcontainers); busca híbrida em
  mini-acervo (~200 trechos); agente com `FakeLLM` roteirizado (laço, limite de rodadas, eventos
  SSE, montagem da análise); API (auth, CRUD, isolamento entre usuários, bloqueio por teto).
- **Frontend:** Vitest + Testing Library (selos, parser SSE, painel de fontes); 1 smoke Playwright
  (login → caso demo → abrir fonte).
- **CI (GitHub Actions):** ruff, pyright, pytest; lint, test e build do web. **Nenhuma chamada paga.**

## 15. Avaliação

1. **Recuperação (custo zero):** ~60 perguntas com alvo esperado (artigo/súmula/tema), rascunhadas
   pelo Claude e revisadas pelo autor. Métricas recall@8 e MRR. Comparações: e5-small × bge-m3;
   vetorial × textual × híbrida. Tabela publicada no README.
2. **Ponta a ponta (paga):** 20 perguntas + 5 casos. Métricas: % de citações verificadas, % de
   citações esperadas presentes, resposta correta "fora do acervo", juiz Haiku em amostra
   ("a citação sustenta a afirmação?"). Custo ~US$ 0,20/rodada com Haiku; uma rodada opcional com
   Sonnet (~US$ 2,50).
3. Comando: `fundamenta-eval recuperacao|ponta-a-ponta [--modelo …]`, gera relatório Markdown em
   `docs/eval/`.

Orçamento: ~US$ 1 desenvolvimento, ~US$ 1 avaliações Haiku, ~US$ 2,50 Sonnet (opcional), resto
reserva para demo/vídeo.

## 16. Estrutura do repositório

```
fundamenta/
  backend/
    pyproject.toml  .python-version
    src/fundamenta/{ingest,retrieval,llm,agent,citations,budget,api}/
    src/fundamenta/data/apelidos.yaml
    migrations/            # Alembic
    tests/{unit,integration,fixtures}/
    evals/{recuperacao,ponta_a_ponta}/
  web/                     # React + TS + Vite
  docker-compose.yml  Dockerfile
  docs/superpowers/specs/  docs/eval/
  .github/workflows/ci.yml
  README.md
```

## 17. Riscos

| Risco | Mitigação |
|---|---|
| Qualidade de OCR/conversão em algumas normas | aviso fixo; link oficial em toda fonte; relatório de falhas da ingestão |
| Parser de artigos falhar em formatos atípicos | fixtures reais + relatório; fallback: trecho por bloco de ~1.000 tokens com `rotulo = "bloco k"` |
| Ingestão lenta na CPU | `--limite` para desenvolvimento; e5-small por padrão; idempotência permite retomar |
| Disponibilidade de `torch`/`sentence-transformers` no Python 3.14 | verificar no início da implementação; alternativa: `fastembed` (ONNX) |
| Haiku insuficiente para análises complexas | modo aprofundado (Sonnet) + avaliação mede a diferença |
| Estourar US$ 5 | teto rígido no medidor; testes e CI com `FakeLLM` |

## 18. Fora do escopo da v1 (próximas etapas)

- Ondas 2 e 3 (decretos, reguladores, estaduais, municipais).
- Parecer/documento versionado (layout B) e exportação `.docx`.
- Rascunho de peças processuais.
- Upload de PDF do processo; redação automática de dados pessoais.
- Verificação semântica de citações em tempo real.
- Hospedagem pública, WhatsApp, servidor MCP, compartilhamento de casos, celular/modo escuro.
- Grafo de remissões entre artigos.
