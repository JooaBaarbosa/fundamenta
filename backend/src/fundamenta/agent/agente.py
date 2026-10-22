"""Laço do agente: chamadas ao LLM intercaladas com buscas no acervo."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

from fundamenta.agent.ferramentas import DEFINICOES, ExecutorFerramentas
from fundamenta.agent.prompts import ESQUEMA_ANALISE, SISTEMA_CASO, SISTEMA_PERGUNTA
from fundamenta.config import Settings
from fundamenta.llm.tipos import LLMClient, RecusaModelo, RequisicaoLLM, RespostaLLM, UsoTokens
from fundamenta.retrieval.tipos import TrechoRecuperado

Modo = Literal["pergunta", "caso"]
Emitir = Callable[[str, dict], None]

AVISO_LIMITE = "Limite de buscas atingido. Conclua com o que já foi encontrado."
PEDIDO_JSON = (
    "Sua última resposta não era um JSON válido. Responda somente com o JSON da análise, "
    "conforme o esquema, sem nenhum texto fora dele."
)
STATUS_REDIGINDO = "redigindo análise"


@dataclass
class ResultadoAgente:
    texto: str | None
    analise: dict | None
    trechos: dict[int, TrechoRecuperado]
    incompleto: bool


class ErroAgente(Exception):
    """O agente não conseguiu produzir uma resposta utilizável."""


def _ler_json(texto: str) -> dict | None:
    try:
        valor = json.loads(texto)
    except ValueError:
        return None
    return valor if isinstance(valor, dict) else None


def _status(nome: str, entrada: dict) -> str | None:
    if nome == "ler_artigo":
        return f"lendo: {entrada.get('norma', '')} {entrada.get('artigo', '')}"
    if nome in ("buscar_legislacao", "buscar_jurisprudencia"):
        return f"buscando: {entrada.get('consulta', '')}"
    return None


class Agente:
    def __init__(self, llm: LLMClient, executor: ExecutorFerramentas, settings: Settings) -> None:
        self._llm = llm
        self._executor = executor
        self._settings = settings

    def executar(
        self,
        *,
        modo: Modo,
        mensagem: str,
        historico: list[dict],
        aprofundado: bool,
        emitir: Emitir,
        antes_de_chamar: Callable[[], None],
        apos_chamar: Callable[[str, UsoTokens], None],
    ) -> ResultadoAgente:
        s = self._settings
        execucao = _Execucao(
            llm=self._llm,
            executor=self._executor,
            modelo=s.llm_model_aprofundado if aprofundado else s.llm_model_padrao,
            effort=s.llm_effort,
            modo=modo,
            mensagens=[*historico, {"role": "user", "content": mensagem}],
            emitir=emitir,
            antes_de_chamar=antes_de_chamar,
            apos_chamar=apos_chamar,
        )
        return execucao.rodar(s.max_rodadas_agente)


class _Execucao:
    """Estado de uma execução do agente."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        executor: ExecutorFerramentas,
        modelo: str,
        effort: str,
        modo: Modo,
        mensagens: list[dict],
        emitir: Emitir,
        antes_de_chamar: Callable[[], None],
        apos_chamar: Callable[[str, UsoTokens], None],
    ) -> None:
        self._llm = llm
        self._executor = executor
        self._modelo = modelo
        self._effort = effort
        self._caso = modo == "caso"
        self._mensagens = mensagens
        self._emitir = emitir
        self._antes = antes_de_chamar
        self._apos = apos_chamar
        self._texto = ""  # texto emitido ao usuário (modo pergunta), somando todas as rodadas
        self._trechos: dict[int, TrechoRecuperado] = {}
        self._redigindo_emitido = False

    def rodar(self, max_rodadas: int) -> ResultadoAgente:
        for rodada in range(max_rodadas):
            if rodada > 0:
                self._status_redigindo()
            resposta = self._chamar(permitir_ferramentas=True)
            if resposta.stop_reason != "tool_use" or not resposta.chamadas:
                return self._concluir(resposta)
            self._usar_ferramentas(resposta)
        ultimo = self._mensagens[-1]
        aviso = {"type": "text", "text": AVISO_LIMITE}
        self._mensagens[-1] = {**ultimo, "content": [*ultimo["content"], aviso]}
        self._status_redigindo()
        return self._concluir(self._chamar(permitir_ferramentas=False))

    def _status_redigindo(self) -> None:
        # modo caso, uma vez por execução: antes da 1ª chamada após resultados de busca
        # (ou, se ainda não emitido, antes da chamada final no limite ou da retentativa do JSON)
        if self._caso and not self._redigindo_emitido:
            self._redigindo_emitido = True
            self._emitir("status", {"texto": STATUS_REDIGINDO})

    def _chamar(self, *, permitir_ferramentas: bool) -> RespostaLLM:
        self._antes()
        req = RequisicaoLLM(
            modelo=self._modelo,
            sistema=SISTEMA_CASO if self._caso else SISTEMA_PERGUNTA,
            mensagens=list(self._mensagens),
            ferramentas=DEFINICOES,
            esquema_saida=ESQUEMA_ANALISE if self._caso else None,
            effort=self._effort,
            permitir_ferramentas=permitir_ferramentas,
        )
        primeiro_pedaco = True

        def ao_texto(pedaco: str) -> None:
            nonlocal primeiro_pedaco
            if self._caso:
                return  # JSON não é exibido em pedaços
            if primeiro_pedaco and self._texto:
                self._delta("\n\n")
            primeiro_pedaco = False
            self._delta(pedaco)

        try:
            resposta = self._llm.gerar(req, ao_texto)
        except RecusaModelo as e:
            if e.uso is not None:
                self._apos(self._modelo, e.uso)
            raise
        self._apos(self._modelo, resposta.uso)
        return resposta

    def _delta(self, texto: str) -> None:
        self._texto += texto
        self._emitir("delta", {"texto": texto})

    def _usar_ferramentas(self, resposta: RespostaLLM) -> None:
        resultados: list[dict] = []
        for chamada in resposta.chamadas:
            status = _status(chamada.nome, chamada.entrada)
            if status is not None:
                self._emitir("status", {"texto": status})
            texto, trechos, erro = self._executor.executar(chamada)
            for t in trechos:
                if t.id not in self._trechos:
                    self._trechos[t.id] = t
                    self._emitir("fonte", asdict(t))
            resultados.append(
                {
                    "type": "tool_result",
                    "tool_use_id": chamada.id,
                    "content": texto,
                    "is_error": erro,
                }
            )
        self._mensagens.append({"role": "assistant", "content": resposta.conteudo_bruto})
        self._mensagens.append({"role": "user", "content": resultados})

    def _concluir(self, resposta: RespostaLLM) -> ResultadoAgente:
        incompleto = resposta.stop_reason == "max_tokens"
        if not self._caso:
            return ResultadoAgente(self._texto, None, self._trechos, incompleto)
        analise = _ler_json(resposta.texto)
        if analise is None and not incompleto:
            self._mensagens.append({"role": "assistant", "content": resposta.conteudo_bruto})
            self._mensagens.append({"role": "user", "content": PEDIDO_JSON})
            self._status_redigindo()
            resposta = self._chamar(permitir_ferramentas=False)
            incompleto = resposta.stop_reason == "max_tokens"
            analise = _ler_json(resposta.texto)
            if analise is None and not incompleto:
                raise ErroAgente("O modelo não devolveu a análise em JSON válido.")
        return ResultadoAgente(None, analise, self._trechos, incompleto)
