"""Envio de mensagem: validações, agente numa thread de trabalho e eventos SSE.

A thread de trabalho tem sessão própria e grava o uso e a resposta mesmo que o cliente
desconecte (o dinheiro já foi gasto); o gerador devolvido só lê a fila de eventos.
"""

import logging
import queue
import threading
from collections.abc import Iterator
from dataclasses import asdict
from decimal import Decimal

import anthropic
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.agent.agente import Agente, ErroAgente, ResultadoAgente
from fundamenta.agent.ferramentas import ExecutorFerramentas
from fundamenta.agent.render import analise_para_markdown, textos_da_resposta
from fundamenta.api import sse
from fundamenta.api.deps import FabricaAcervo
from fundamenta.api.esquemas import MensagemIn
from fundamenta.budget.medidor import Medidor, OrcamentoExcedido
from fundamenta.citations.verificador import verificar
from fundamenta.config import Settings
from fundamenta.llm.tipos import LLMClient, RecusaModelo, UsoTokens
from fundamenta.models import Caso, Mensagem

log = logging.getLogger(__name__)

INTERVALO_PING = 15.0  # segundos sem eventos até enviar um comentário `: ping`
_CASAS = Decimal("0.000001")
_FIM = object()

SEM_LLM = "Configure ANTHROPIC_API_KEY para enviar mensagens."
OCUPADO = "Aguarde a resposta anterior terminar."
ERRO_LLM = "Falha ao consultar o modelo de linguagem. Tente novamente em instantes."
ERRO_RECUSA = "O modelo recusou esta solicitação. Reformule a mensagem e tente novamente."
ERRO_INTERNO = "Erro interno ao processar a mensagem. Tente novamente."


class Ativos:
    """Usuários com uma mensagem em processamento (no máximo uma por usuário)."""

    def __init__(self) -> None:
        self._ids: dict[int, object] = {}
        self._trava = threading.Lock()

    def reservar(self, usuario_id: int) -> object | None:
        """Reserva o usuário e devolve o token da reserva (`None` se já estiver ativo)."""
        with self._trava:
            if usuario_id in self._ids:
                return None
            token = object()
            self._ids[usuario_id] = token
            return token

    def liberar(self, usuario_id: int, token: object) -> None:
        """Libera só se a reserva ainda for a do `token` (liberação tardia não afeta outra)."""
        with self._trava:
            if self._ids.get(usuario_id) is token:
                del self._ids[usuario_id]

    def __contains__(self, usuario_id: object) -> bool:
        with self._trava:
            return usuario_id in self._ids


def _milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _dinheiro(valor: Decimal) -> str:
    return f"{valor:.2f}".replace(".", ",")


def _historico(sessao: Session, caso_id: int) -> list[dict]:
    """Pares pergunta/resposta anteriores; perguntas sem resposta válida ficam de fora."""
    mensagens = sessao.scalars(
        select(Mensagem)
        .where(Mensagem.caso_id == caso_id)
        .order_by(Mensagem.criado_em, Mensagem.id)
    )
    historico: list[dict] = []
    pendente: str | None = None
    for m in mensagens:
        if m.papel == "usuario":
            pendente = m.conteudo.get("texto")
            continue
        resposta = (
            None if m.status == "erro" else (m.conteudo.get("texto") or m.conteudo.get("markdown"))
        )
        if pendente and resposta:
            historico += [
                {"role": "user", "content": pendente},
                {"role": "assistant", "content": resposta},
            ]
        pendente = None
    return historico


def processar(
    *,
    sessao: Session,
    caso: Caso,
    usuario_id: int,
    dados: MensagemIn,
    llm: LLMClient | None,
    settings: Settings,
    fabrica: sessionmaker[Session],
    fabrica_acervo: FabricaAcervo,
    ativos: Ativos,
) -> Iterator[str]:
    """Valida, grava a mensagem do usuário, dispara a thread de trabalho e devolve o gerador SSE.

    As validações acontecem antes de gravar qualquer coisa (e antes da resposta começar).
    """
    limite = settings.max_chars_mensagem
    if len(dados.texto) > limite:
        raise HTTPException(422, f"Mensagem muito longa (máx. {_milhar(limite)} caracteres).")
    if llm is None:
        raise HTTPException(503, SEM_LLM)
    token = ativos.reservar(usuario_id)
    if token is None:
        raise HTTPException(409, OCUPADO)
    try:
        historico = _historico(sessao, caso.id)
        sessao.add(
            Mensagem(
                caso_id=caso.id, papel="usuario", modo=dados.modo, conteudo={"texto": dados.texto}
            )
        )
        caso.atualizado_em = func.now()
        sessao.commit()
        fila: queue.Queue[object] = queue.Queue()  # sem limite: a thread nunca espera o cliente
        trabalho = _Trabalho(
            fila=fila,
            fabrica=fabrica,
            fabrica_acervo=fabrica_acervo,
            llm=llm,
            settings=settings,
            ativos=ativos,
            usuario_id=usuario_id,
            token=token,
            caso_id=caso.id,
            dados=dados,
            historico=historico,
        )
        threading.Thread(
            target=trabalho.rodar, name=f"mensagem-caso-{caso.id}", daemon=True
        ).start()
    except BaseException:
        ativos.liberar(usuario_id, token)
        raise
    return _ler_fila(fila)


def _ler_fila(fila: queue.Queue[object]) -> Iterator[str]:
    while True:
        try:
            item = fila.get(timeout=INTERVALO_PING)
        except queue.Empty:
            yield sse.PING
            continue
        if item is _FIM:
            return
        assert isinstance(item, str)
        yield item


class _Trabalho:
    """Execução do agente na thread de trabalho, com sessão própria."""

    def __init__(
        self,
        *,
        fila: queue.Queue[object],
        fabrica: sessionmaker[Session],
        fabrica_acervo: FabricaAcervo,
        llm: LLMClient,
        settings: Settings,
        ativos: Ativos,
        usuario_id: int,
        token: object,
        caso_id: int,
        dados: MensagemIn,
        historico: list[dict],
    ) -> None:
        self._fila = fila
        self._fabrica = fabrica
        self._fabrica_acervo = fabrica_acervo
        self._llm = llm
        self._settings = settings
        self._ativos = ativos
        self._usuario_id = usuario_id
        self._token = token
        self._liberado = False
        self._caso_id = caso_id
        self._dados = dados
        self._historico = historico
        self._parcial = ""  # texto já transmitido, guardado se a execução falhar

    def rodar(self) -> None:
        try:
            with self._fabrica() as sessao:
                self._executar(sessao)
        except Exception:
            log.exception("Falha ao processar a mensagem do caso %s", self._caso_id)
            self._emitir("erro", {"codigo": "interno", "mensagem": ERRO_INTERNO})
        finally:
            self._liberar()
            self._fila.put(_FIM)

    def _liberar(self) -> None:
        """Libera o usuário uma única vez, no mais tardar ao fim da thread."""
        if not self._liberado:
            self._liberado = True
            self._ativos.liberar(self._usuario_id, self._token)

    def _emitir(self, evento: str, dados: dict) -> None:
        if evento == "delta":
            self._parcial += dados["texto"]
        self._fila.put(sse.formatar(evento, dados))

    def _executar(self, sessao: Session) -> None:
        s = self._settings
        medidor = Medidor(sessao, s)
        acervo = self._fabrica_acervo(sessao)
        resposta = Mensagem(
            caso_id=self._caso_id,
            papel="assistente",
            modo=self._dados.modo,
            conteudo={},
            modelo=s.llm_model_aprofundado if self._dados.aprofundado else s.llm_model_padrao,
            status="erro",
        )
        sessao.add(resposta)
        sessao.commit()  # id para ligar as linhas de uso; o resultado final atualiza a linha

        usos: list[UsoTokens] = []
        custo = Decimal(0)

        def apos_chamar(modelo: str, uso: UsoTokens) -> None:
            nonlocal custo
            custo += medidor.registrar(self._usuario_id, resposta.id, modelo, uso).quantize(_CASAS)
            usos.append(uso)
            sessao.commit()  # o gasto é gravado já: o teto global enxerga o que está em curso

        resultado: ResultadoAgente | None = None
        erro: dict | None = None
        try:
            resultado = Agente(self._llm, ExecutorFerramentas(acervo), s).executar(
                modo=self._dados.modo,
                mensagem=self._dados.texto,
                historico=self._historico,
                aprofundado=self._dados.aprofundado,
                emitir=self._emitir,
                antes_de_chamar=lambda: medidor.verificar(self._usuario_id),
                apos_chamar=apos_chamar,
            )
        except OrcamentoExcedido as e:
            erro = {
                "codigo": "orcamento",
                "mensagem": _mensagem_orcamento(medidor, e, self._usuario_id),
            }
        except RecusaModelo:
            erro = {"codigo": "recusa", "mensagem": ERRO_RECUSA}
        except anthropic.APIError:
            log.exception("Erro da API Anthropic")
            erro = {"codigo": "llm", "mensagem": ERRO_LLM}
        except ErroAgente as e:
            erro = {"codigo": "llm", "mensagem": str(e)}
        except Exception:
            log.exception("Erro inesperado no agente")
            erro = {"codigo": "interno", "mensagem": ERRO_INTERNO}

        relatorio = None
        try:
            if resultado is not None and resultado.analise is not None:
                analise = resultado.analise
                self._emitir(
                    "analise", {"analise": analise, "markdown": analise_para_markdown(analise)}
                )
            if resultado is None:
                conteudo: dict = {
                    "erro": erro,
                    **({"texto": self._parcial} if self._parcial else {}),
                }
                status = "erro"
            else:
                conteudo, textos = self._conteudo(resultado)
                relatorio = verificar(textos, set(resultado.trechos), acervo, acervo.apelidos)
                resposta.citacoes = [asdict(c) for c in relatorio.citacoes]
                status = "incompleto" if resultado.incompleto else "ok"
            resposta.conteudo = conteudo
            resposta.status = status
            self._gravar_totais(resposta, usos, custo)
            sessao.commit()
        except Exception:
            log.exception("Falha ao finalizar a mensagem do caso %s", self._caso_id)
            sessao.rollback()  # o uso já foi commitado a cada chamada
            relatorio = None
            erro = {"codigo": "interno", "mensagem": ERRO_INTERNO}
            resposta.conteudo = {
                "erro": erro,
                **({"texto": self._parcial} if self._parcial else {}),
            }
            resposta.citacoes = []
            resposta.status = "erro"
            self._gravar_totais(resposta, usos, custo)
            sessao.commit()
        self._liberar()  # antes do `done`: o cliente já pode reenviar

        if relatorio is not None:
            self._emitir("citacoes", {"citacoes": resposta.citacoes, "resumo": relatorio.resumo()})
        if erro is not None:
            self._emitir("erro", erro)
        self._emitir(
            "done",
            {
                "mensagem_id": resposta.id,
                "tokens_entrada": resposta.tokens_entrada,
                "tokens_saida": resposta.tokens_saida,
                "custo_usd": resposta.custo_usd,
            },
        )

    @staticmethod
    def _gravar_totais(resposta: Mensagem, usos: list[UsoTokens], custo: Decimal) -> None:
        resposta.tokens_entrada = sum(u.entrada + u.cache_leitura + u.cache_escrita for u in usos)
        resposta.tokens_saida = sum(u.saida for u in usos)
        resposta.custo_usd = custo

    def _conteudo(self, resultado: ResultadoAgente) -> tuple[dict, list[str]]:
        """Conteúdo gravado da resposta e os textos cujas citações são verificadas."""
        fontes = list(resultado.trechos)
        if self._dados.modo == "pergunta":
            texto = resultado.texto or ""
            return {"texto": texto, "fontes": fontes}, textos_da_resposta("pergunta", texto, None)
        analise = resultado.analise
        if analise is None:
            return {"analise": None, "markdown": None, "fontes": fontes}, []
        markdown = analise_para_markdown(analise)
        textos = textos_da_resposta("caso", None, analise)
        return {"analise": analise, "markdown": markdown, "fontes": fontes}, textos


def _mensagem_orcamento(medidor: Medidor, erro: OrcamentoExcedido, usuario_id: int) -> str:
    r = medidor.resumo(usuario_id)
    usado, teto = (
        (r.usado_global, r.teto_global)
        if erro.escopo == "global"
        else (r.usado_usuario, r.teto_usuario)
    )
    return f"Limite de gasto atingido (US$ {_dinheiro(usado)} de US$ {_dinheiro(teto)})."
