"""Avaliação de ponta a ponta: agente + verificador de citações + juiz de suporte.

Métricas (todas sobre os itens que o agente respondeu sem erro):

- `pct_verificadas`: citações com selo "verificada" / total de citações emitidas nas respostas.
- `pct_esperadas_presentes`: média, sobre os itens com `citacoes_esperadas`, da fração das citações
  esperadas ("urn#chave") cujo trecho a resposta citou (por id `[T…]` ou por texto, qualquer selo).
- `recusa_correta_fora`: fração dos itens `fora_do_acervo` cuja resposta contém "não encontrei no
  acervo" (sem diferenciar caixa nem acentos); n/d se não há itens fora do acervo.
- `recusa_indevida_no_acervo`: fração dos demais itens (que o acervo cobre) cuja resposta contém
  essa mesma frase; n/d se não há tais itens. Quanto menor, melhor.
- `pct_sustentadas`: fração dos pares (afirmação, trecho citado) da amostra que o juiz (Haiku)
  considera sustentados pelo trecho. A amostra é determinística (semente fixa).
"""

import json
import random
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Protocol

import yaml

from fundamenta.agent.agente import Agente, Modo
from fundamenta.agent.prompts import ESQUEMA_JUIZ, SISTEMA_JUIZ
from fundamenta.agent.render import analise_para_markdown, textos_da_resposta
from fundamenta.apelidos import RefNorma
from fundamenta.budget.medidor import OrcamentoExcedido
from fundamenta.budget.precos import custo
from fundamenta.citations.verificador import ResolvedorAcervo, ids_citados, verificar
from fundamenta.evals.metricas import diz_sem_base, fracao_esperadas_citadas
from fundamenta.llm.tipos import LLMClient, RecusaModelo, RequisicaoLLM, UsoTokens

MODELO_JUIZ = "claude-haiku-5-5"
SEMENTE = 20261022
AMOSTRA_JUIZ = 30
MAX_CHARS_TRECHO = 6000

# Hipóteses de custo do `--estimar` (US$); aproximações para planejar, não garantias.
CUSTO_ITEM_USD: dict[str, Decimal] = {"haiku": Decimal("0.005"), "sonnet": Decimal("0.09")}
CUSTO_JUIZ_PAR_USD = Decimal("0.0002")  # ~1.000 tokens de entrada + ~100 de saída no Haiku

AntesDeChamar = Callable[[], None]
AposChamar = Callable[[str, UsoTokens], None]


class AcervoAvaliacao(ResolvedorAcervo, Protocol):
    @property
    def apelidos(self) -> Mapping[str, RefNorma]: ...


@dataclass(frozen=True)
class Item:
    id: str
    modo: Modo
    texto: str
    citacoes_esperadas: frozenset[str]  # "{urn}#{rotulo_chave}"
    fora_do_acervo: bool


@dataclass
class ResultadoItem:
    id: str
    n_citacoes: int = 0
    n_verificadas: int = 0
    esperadas_presentes: float | None = None  # None: item sem citações esperadas
    fora_do_acervo: bool = False
    recusou: bool | None = None  # a resposta contém "não encontrei no acervo"
    erro: str | None = None


@dataclass
class RelatorioE2E:
    itens: list[ResultadoItem] = field(default_factory=list)
    n_planejados: int = 0
    pct_verificadas: float | None = None  # None: nenhuma citação emitida
    pct_esperadas_presentes: float | None = None  # None: sem itens com citações esperadas
    recusa_correta_fora: float | None = None  # None: sem itens fora do acervo
    recusa_indevida_no_acervo: float | None = None  # None: sem itens no acervo
    pct_sustentadas: float | None = None  # None: sem juiz ou sem pares
    pares_julgados: int = 0
    custo_usd: Decimal = Decimal(0)
    parcial: bool = False  # orçamento esgotado, item com erro ou juiz interrompido
    interrompido: bool = False  # orçamento esgotado: nada mais é chamado
    pares_ignorados: int = 0  # pares que o juiz não chegou a julgar

    @property
    def n_respondidos(self) -> int:
        return sum(i.erro is None for i in self.itens)


@dataclass(frozen=True)
class Par:
    item_id: str
    afirmacao: str
    trecho_id: int


def carregar_itens(caminho: Path) -> list[Item]:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    return [
        Item(
            str(i["id"]),
            i["modo"],
            i["texto"],
            frozenset(i["citacoes_esperadas"]),
            bool(i["fora_do_acervo"]),
        )
        for i in dados
    ]


# uma "afirmação" termina na última citação [T…] de uma sequência, com pontuação opcional
_SEGMENTO = re.compile(r"(.+?(?:\s*\[T\d+\])+[.;:,]?)(?:\s+|$)", re.DOTALL)
_CITACAO = re.compile(r"\s*(?:\[T\d+\]|\"T\d+\")[.;:,]?")


def pares_afirmacao_trecho(
    textos: Sequence[str], ids_recuperados: set[int]
) -> list[tuple[str, int]]:
    """Pares (afirmação, id do trecho) dos ids `[T…]` que o agente recuperou, na ordem do texto."""
    pares: list[tuple[str, int]] = []
    for texto in textos:
        for linha in texto.splitlines():
            for segmento in _SEGMENTO.findall(linha):
                afirmacao = " ".join(_CITACAO.sub("", segmento).split()).lstrip("-*• ").strip()
                if not afirmacao:
                    continue
                pares += [(afirmacao, i) for i in ids_citados(segmento) if i in ids_recuperados]
    return pares


def estimar(n_itens: int, modelo: str, amostra_juiz: int, com_juiz: bool) -> Decimal:
    """Custo previsto (teto) em US$, sem chamar a API."""
    total = CUSTO_ITEM_USD[modelo] * n_itens
    if com_juiz:
        total += CUSTO_JUIZ_PAR_USD * amostra_juiz
    return total


def descrever_estimativa(n_itens: int, modelo: str, amostra_juiz: int, com_juiz: bool) -> str:
    total = estimar(n_itens, modelo, amostra_juiz, com_juiz)
    linhas = [
        f"Itens: {n_itens} x ~US$ {CUSTO_ITEM_USD[modelo]} ({modelo}) = "
        f"US$ {CUSTO_ITEM_USD[modelo] * n_itens:.2f}"
    ]
    if com_juiz:
        linhas.append(
            f"Juiz (Haiku): até {amostra_juiz} pares x ~US$ {CUSTO_JUIZ_PAR_USD} = "
            f"US$ {CUSTO_JUIZ_PAR_USD * amostra_juiz:.2f}"
        )
    linhas.append(f"Custo previsto: ~US$ {total:.2f} (estimativa; nada foi chamado)")
    return "\n".join(linhas)


def _chave(acervo: AcervoAvaliacao, trecho_id: int) -> str | None:
    t = acervo.trecho(trecho_id)
    return None if t is None else f"{t.norma_urn}#{t.rotulo_chave}"


class _Execucao:
    """Estado de uma avaliação: custo acumulado e ganchos de orçamento."""

    def __init__(self, antes: AntesDeChamar | None, apos: AposChamar | None) -> None:
        self.custo = Decimal(0)
        self._antes = antes
        self._apos = apos

    def antes(self) -> None:
        if self._antes is not None:
            self._antes()

    def apos(self, modelo: str, uso: UsoTokens) -> None:
        self.custo += custo(modelo, uso)
        if self._apos is not None:
            self._apos(modelo, uso)


def _responder(
    item: Item,
    agente: Agente,
    acervo: AcervoAvaliacao,
    aprofundado: bool,
    exec_: _Execucao,
) -> tuple[ResultadoItem, list[Par], set[int]]:
    resultado = agente.executar(
        modo=item.modo,
        mensagem=item.texto,
        historico=[],
        aprofundado=aprofundado,
        emitir=lambda _evento, _dados: None,
        antes_de_chamar=exec_.antes,
        apos_chamar=exec_.apos,
    )
    textos = textos_da_resposta(item.modo, resultado.texto, resultado.analise)
    resposta = (
        resultado.texto or ""
        if item.modo == "pergunta"
        else analise_para_markdown(resultado.analise)
        if resultado.analise
        else ""
    )
    recuperados = set(resultado.trechos)
    relatorio = verificar(textos, recuperados, acervo, acervo.apelidos)
    citados = {k for c in relatorio.citacoes if c.trecho_id and (k := _chave(acervo, c.trecho_id))}
    linha = ResultadoItem(
        item.id,
        n_citacoes=len(relatorio.citacoes),
        n_verificadas=relatorio.contagem["verificada"],
        esperadas_presentes=(
            fracao_esperadas_citadas(item.citacoes_esperadas, citados)
            if item.citacoes_esperadas
            else None
        ),
        fora_do_acervo=item.fora_do_acervo,
        recusou=diz_sem_base(resposta),
    )
    pares = [Par(item.id, a, i) for a, i in pares_afirmacao_trecho(textos, recuperados)]
    return linha, pares, recuperados


def _julgar(
    pares: Sequence[Par], acervo: AcervoAvaliacao, juiz: LLMClient, exec_: _Execucao
) -> tuple[int, int, int, bool]:
    """Devolve (julgados, sustentados, ignorados, interrompido)."""
    julgados = sustentados = ignorados = 0
    for par in pares:
        trecho = acervo.trecho(par.trecho_id)
        if trecho is None:
            ignorados += 1
            continue
        requisicao = RequisicaoLLM(
            modelo=MODELO_JUIZ,
            sistema=SISTEMA_JUIZ,
            mensagens=[
                {
                    "role": "user",
                    "content": (
                        f"AFIRMAÇÃO:\n{par.afirmacao}\n\n"
                        f"TRECHO ({trecho.titulo_norma}, {trecho.rotulo}):\n"
                        f"{trecho.texto[:MAX_CHARS_TRECHO]}"
                    ),
                }
            ],
            ferramentas=[],
            esquema_saida=ESQUEMA_JUIZ,
            effort="low",
            max_tokens=4000,
            permitir_ferramentas=False,
        )
        try:
            exec_.antes()
            resposta = juiz.gerar(requisicao, lambda _pedaco: None)
        except OrcamentoExcedido:
            return julgados, sustentados, ignorados, True
        except RecusaModelo as e:
            if e.uso is not None:
                exec_.apos(MODELO_JUIZ, e.uso)
            ignorados += 1
            continue
        except Exception:  # falha de rede/API: pula o par, não perde a rodada
            ignorados += 1
            continue
        exec_.apos(MODELO_JUIZ, resposta.uso)
        try:
            veredito = json.loads(resposta.texto)
            sustenta = veredito["sustenta"]
        except ValueError, KeyError, TypeError:
            ignorados += 1
            continue
        if not isinstance(sustenta, bool):
            ignorados += 1
            continue
        julgados += 1
        sustentados += sustenta
    return julgados, sustentados, ignorados, False


def avaliar_ponta_a_ponta(
    itens: Sequence[Item],
    agente: Agente,
    acervo: AcervoAvaliacao,
    juiz: LLMClient | None,
    amostra_juiz: int = AMOSTRA_JUIZ,
    *,
    aprofundado: bool = False,
    antes_de_chamar: AntesDeChamar | None = None,
    apos_chamar: AposChamar | None = None,
    semente: int = SEMENTE,
    relatorio: RelatorioE2E | None = None,
) -> RelatorioE2E:
    """Roda os itens pelo agente, confere as citações e, com `juiz`, julga uma amostra de pares.

    `antes_de_chamar` pode levantar `OrcamentoExcedido`: a avaliação para limpa e devolve o
    relatório parcial (`parcial=True`) com o que já foi medido.
    """
    exec_ = _Execucao(antes_de_chamar, apos_chamar)
    rel = relatorio if relatorio is not None else RelatorioE2E()
    rel.n_planejados = len(itens)
    try:
        _rodar(itens, agente, acervo, juiz, amostra_juiz, aprofundado, semente, exec_, rel)
    finally:  # mesmo diante de um erro inesperado, o relatório entregue reflete o que foi medido
        _agregar(rel)
        rel.custo_usd = exec_.custo
    return rel


def _rodar(
    itens: Sequence[Item],
    agente: Agente,
    acervo: AcervoAvaliacao,
    juiz: LLMClient | None,
    amostra_juiz: int,
    aprofundado: bool,
    semente: int,
    exec_: _Execucao,
    rel: RelatorioE2E,
) -> None:
    pares: list[Par] = []
    for item in itens:
        try:
            linha, novos, _ = _responder(item, agente, acervo, aprofundado, exec_)
        except OrcamentoExcedido:
            rel.parcial = rel.interrompido = True
            break
        except Exception as e:  # ErroAgente, recusa, API/rede/timeout: registra e segue
            rel.parcial = True
            linha, novos = ResultadoItem(item.id, erro=type(e).__name__ + f": {e}"), []
        rel.itens.append(linha)
        pares += novos

    if juiz is not None and pares and not rel.interrompido:
        amostra = random.Random(semente).sample(pares, min(amostra_juiz, len(pares)))
        julgados, sustentados, ignorados, interrompido = _julgar(amostra, acervo, juiz, exec_)
        rel.pares_julgados = julgados
        rel.pares_ignorados = ignorados
        rel.interrompido = interrompido
        rel.parcial = rel.parcial or interrompido
        if julgados:
            rel.pct_sustentadas = sustentados / julgados


def _agregar(rel: RelatorioE2E) -> None:
    ok = [i for i in rel.itens if i.erro is None]
    total_citacoes = sum(i.n_citacoes for i in ok)
    if total_citacoes:
        rel.pct_verificadas = sum(i.n_verificadas for i in ok) / total_citacoes
    esperadas = [i.esperadas_presentes for i in ok if i.esperadas_presentes is not None]
    if esperadas:
        rel.pct_esperadas_presentes = sum(esperadas) / len(esperadas)
    fora = [i for i in ok if i.fora_do_acervo]
    dentro = [i for i in ok if not i.fora_do_acervo]
    if fora:
        rel.recusa_correta_fora = sum(bool(i.recusou) for i in fora) / len(fora)
    if dentro:
        rel.recusa_indevida_no_acervo = sum(bool(i.recusou) for i in dentro) / len(dentro)


def _pct(valor: float | None) -> str:
    return "n/d" if valor is None else f"{valor:.1%}"


def formatar_tabela(rel: RelatorioE2E) -> str:
    sustentadas = _pct(rel.pct_sustentadas)
    return "\n".join(
        [
            "| Métrica | Valor |",
            "|---|---|",
            f"| Itens respondidos | {rel.n_respondidos}/{rel.n_planejados} |",
            f"| Citações verificadas | {_pct(rel.pct_verificadas)} |",
            f"| Citações esperadas presentes | {_pct(rel.pct_esperadas_presentes)} |",
            f"| Recusa correta fora do acervo | {_pct(rel.recusa_correta_fora)} |",
            "| Recusa indevida no acervo (menor é melhor) | "
            f"{_pct(rel.recusa_indevida_no_acervo)} |",
            f"| Afirmações sustentadas (juiz, {rel.pares_julgados} pares, "
            f"{rel.pares_ignorados} ignorados) | {sustentadas} |",
            f"| Custo | US$ {rel.custo_usd:.4f} |",
        ]
    )


def formatar_itens(rel: RelatorioE2E) -> str:
    linhas = ["| Item | Citações | Verificadas | Esperadas presentes | Fora do acervo | Recusou |"]
    linhas.append("|---|---|---|---|---|---|")
    for i in rel.itens:
        if i.erro is not None:
            linhas.append(f"| {i.id} | erro: {i.erro} | | | | |")
            continue
        esperadas = "-" if i.esperadas_presentes is None else f"{i.esperadas_presentes:.0%}"
        linhas.append(
            f"| {i.id} | {i.n_citacoes} | {i.n_verificadas} | {esperadas} | "
            f"{'sim' if i.fora_do_acervo else 'não'} | {'sim' if i.recusou else 'não'} |"
        )
    return "\n".join(linhas)
