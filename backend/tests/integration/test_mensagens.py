import json
import threading
from collections.abc import Callable, Iterator
from decimal import Decimal

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.agent.render import analise_para_markdown
from fundamenta.api import servico_mensagens
from fundamenta.api.deps import get_llm
from fundamenta.llm.fake import FakeLLM
from fundamenta.llm.tipos import (
    ChamadaFerramenta,
    RecusaModelo,
    RequisicaoLLM,
    RespostaLLM,
    UsoTokens,
)
from fundamenta.models import Caso, Mensagem, Trecho, UsoLLM

pytestmark = pytest.mark.integration

SENHA = "senha-segura-123"
URN_CLT = "urn:lex:br:federal:decreto.lei:1943-05-01;5452"
URN_CF = "urn:lex:br:federal:constituicao:1988-10-05;1988"
USO = UsoTokens(1000, 500)


# --- auxiliares ---


def _eventos(corpo: str) -> list[tuple[str, dict]]:
    """Eventos SSE (`event` + `data`), ignorando comentários (`: ping`)."""
    eventos = []
    for bloco in corpo.strip().split("\n\n"):
        campos = dict(
            linha.split(": ", 1) for linha in bloco.split("\n") if not linha.startswith(":")
        )
        if campos:
            eventos.append((campos["event"], json.loads(campos["data"])))
    return eventos


def _tipos(eventos: list[tuple[str, dict]]) -> list[str]:
    return [t for t, _ in eventos]


def _ler(norma: str, artigo: str, id: str = "c1") -> RespostaLLM:
    chamada = ChamadaFerramenta(id, "ler_artigo", {"norma": norma, "artigo": artigo})
    bruto = [{"type": "tool_use", "id": id, "name": chamada.nome, "input": chamada.entrada}]
    return RespostaLLM("", [chamada], "tool_use", USO, bruto)


def _final(texto: str, stop: str = "end_turn") -> RespostaLLM:
    return RespostaLLM(texto, [], stop, USO, [{"type": "text", "text": texto}])


def _id_trecho(fabrica: sessionmaker[Session], urn: str, chave: str) -> int:
    with fabrica() as s:
        return s.scalars(
            select(Trecho.id).where(
                Trecho.norma_urn == urn, Trecho.rotulo_chave == chave, Trecho.parte == 0
            )
        ).one()


def _mensagens(fabrica: sessionmaker[Session], caso_id: int) -> list[Mensagem]:
    with fabrica() as s:
        consulta = select(Mensagem).where(Mensagem.caso_id == caso_id).order_by(Mensagem.id)
        return list(s.scalars(consulta))


def _usos(fabrica: sessionmaker[Session]) -> list[UsoLLM]:
    with fabrica() as s:
        return list(s.scalars(select(UsoLLM).order_by(UsoLLM.id)))


def _usar_llm(c: TestClient, llm: object) -> None:
    c.app.dependency_overrides[get_llm] = lambda: llm  # type: ignore[attr-defined]


def _ajustar(c: TestClient, **valores: object) -> None:
    app = c.app
    app.state.settings = app.state.settings.model_copy(update=valores)  # type: ignore[attr-defined]


ESPERA_MAXIMA = 120  # segundos; só protege contra travamento, nunca mede tempo


def _threads_de_trabalho() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name.startswith("mensagem-caso-")]


@pytest.fixture(autouse=True)
def _sem_threads_pendentes() -> Iterator[None]:
    """Cada teste começa sem threads de trabalho de testes anteriores (ids de caso se repetem).

    Depois do `done` a thread ainda termina de sair; sem esperar por ela, o próximo teste
    poderia encontrar duas threads `mensagem-caso-1`.
    """
    yield
    for thread in _threads_de_trabalho():
        _terminar(thread)


def _thread_do_caso(caso_id: int) -> threading.Thread:
    """A thread de trabalho do caso (iniciada antes de a resposta começar)."""
    [thread] = [t for t in threading.enumerate() if t.name == f"mensagem-caso-{caso_id}"]
    return thread


def _terminar(thread: threading.Thread) -> None:
    thread.join(timeout=ESPERA_MAXIMA)
    assert not thread.is_alive()


class LLMBloqueado(FakeLLM):
    """FakeLLM que para na chamada `bloquear_na` (1-based) até `liberar` ser acionado."""

    def __init__(self, roteiro: list[RespostaLLM], bloquear_na: int) -> None:
        super().__init__(roteiro)
        self.entrou = threading.Event()
        self.liberar = threading.Event()
        self._bloquear_na = bloquear_na

    def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM:
        if len(self.requisicoes) + 1 == self._bloquear_na:
            self.entrou.set()
            if not self.liberar.wait(ESPERA_MAXIMA):  # só evita travar a suíte para sempre
                raise RuntimeError("teste não liberou o LLM")
        return super().gerar(req, ao_texto)


class LLMQueFalha:
    def __init__(self, erro: Exception) -> None:
        self._erro = erro
        self.chamadas = 0

    def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM:
        self.chamadas += 1
        raise self._erro


@pytest.fixture
def ana(cliente_acervo: TestClient) -> TestClient:
    r = cliente_acervo.post("/api/auth/registrar", json={"email": "ana@x.com", "senha": SENHA})
    assert r.status_code == 201
    return cliente_acervo


@pytest.fixture
def caso_id(ana: TestClient) -> int:
    r = ana.post("/api/casos", json={"titulo": "Gestante"})
    assert r.status_code == 201
    return r.json()["id"]


def _enviar(c: TestClient, caso_id: int, texto: str, modo: str = "pergunta", **extra: object):
    return c.post(f"/api/casos/{caso_id}/mensagens", json={"texto": texto, "modo": modo, **extra})


# --- testes ---


def test_pergunta_fluxo_completo(ana: TestClient, caso_id: int, fabrica: sessionmaker[Session]):
    id_clt = _id_trecho(fabrica, URN_CLT, "art. 391-a")
    resposta = f"Sim: a gestante tem estabilidade provisória [T{id_clt}]."
    _usar_llm(ana, FakeLLM([_ler("CLT", "391-A"), _final(resposta)]))

    r = _enviar(ana, caso_id, "Gestante tem estabilidade?")

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    eventos = _eventos(r.text)
    tipos = _tipos(eventos)
    assert tipos[:2] == ["status", "fonte"]
    assert set(tipos[2:-2]) == {"delta"}
    assert tipos[-2:] == ["citacoes", "done"]
    assert eventos[1][1]["id"] == id_clt
    assert "".join(d["texto"] for t, d in eventos if t == "delta") == resposta

    citacoes = eventos[-2][1]
    assert citacoes["citacoes"] == [
        {
            "rotulo": "Decreto-Lei nº 5.452 de 01/05/1943, Art. 391-A",
            "selo": "verificada",
            "trecho_id": id_clt,
            "origem": "id",
        }
    ]
    assert citacoes["resumo"] == "1 citação · 1 verificada"

    done = eventos[-1][1]
    assert set(done) == {"mensagem_id", "tokens_entrada", "tokens_saida", "custo_usd"}
    assert isinstance(done["custo_usd"], str) and Decimal(done["custo_usd"]) > 0
    assert (done["tokens_entrada"], done["tokens_saida"]) == (2000, 1000)

    usuario, assistente = _mensagens(fabrica, caso_id)
    assert (usuario.papel, usuario.modo, usuario.conteudo) == (
        "usuario",
        "pergunta",
        {"texto": "Gestante tem estabilidade?"},
    )
    assert assistente.id == done["mensagem_id"]
    assert (assistente.papel, assistente.status, assistente.modelo) == (
        "assistente",
        "ok",
        "claude-haiku-5-5",
    )
    assert assistente.conteudo == {"texto": resposta, "fontes": [id_clt]}
    assert assistente.citacoes == citacoes["citacoes"]
    assert assistente.custo_usd == Decimal(done["custo_usd"])

    usos = _usos(fabrica)
    assert len(usos) == 2
    assert {u.mensagem_id for u in usos} == {assistente.id}
    assert sum(u.custo_usd for u in usos) == assistente.custo_usd

    historico = ana.get(f"/api/casos/{caso_id}/mensagens").json()
    assert [m["papel"] for m in historico] == ["usuario", "assistente"]


def test_historico_vai_para_o_agente(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([_final("Primeira resposta.")]))
    _enviar(ana, caso_id, "Primeira pergunta")
    llm = FakeLLM([_final("Segunda resposta.")])
    _usar_llm(ana, llm)

    _enviar(ana, caso_id, "Segunda pergunta")

    assert llm.requisicoes[0].mensagens == [
        {"role": "user", "content": "Primeira pergunta"},
        {"role": "assistant", "content": "Primeira resposta."},
        {"role": "user", "content": "Segunda pergunta"},
    ]


def test_caso_emite_analise_com_markdown(
    ana: TestClient, caso_id: int, fabrica: sessionmaker[Session]
):
    id_adct = _id_trecho(fabrica, URN_CF, "adct:art. 10")
    analise = {
        "fatos_relevantes": ["Empregada dispensada grávida."],
        "questoes_juridicas": [
            {
                "questao": "Há estabilidade?",
                "fundamentos": [
                    {"afirmacao": "É vedada a dispensa da gestante.", "citacoes": [f"T{id_adct}"]}
                ],
                "jurisprudencia": [],
            }
        ],
        "teses_possiveis": ["Reintegração."],
        "riscos_e_contrapontos": [],
        "informacoes_faltantes": [],
        "proximos_passos": [],
    }
    _usar_llm(ana, FakeLLM([_ler("ADCT", "10"), _final(json.dumps(analise))]))

    r = _enviar(ana, caso_id, "Minha cliente foi dispensada grávida.", modo="caso")

    eventos = _eventos(r.text)
    assert _tipos(eventos) == ["status", "fonte", "status", "analise", "citacoes", "done"]
    assert eventos[3][1] == {"analise": analise, "markdown": analise_para_markdown(analise)}
    [citacao] = eventos[4][1]["citacoes"]
    assert (citacao["trecho_id"], citacao["selo"]) == (id_adct, "verificada")
    _, assistente = _mensagens(fabrica, caso_id)
    assert assistente.modo == "caso" and assistente.status == "ok"
    assert assistente.conteudo == {
        "analise": analise,
        "markdown": analise_para_markdown(analise),
        "fontes": [id_adct],
    }


def test_caso_incompleto_sem_analise(ana: TestClient, caso_id: int, fabrica):
    _usar_llm(ana, FakeLLM([_final('{"fatos_relevantes": ["', stop="max_tokens")]))

    eventos = _eventos(_enviar(ana, caso_id, "Relato.", modo="caso").text)

    assert _tipos(eventos) == ["citacoes", "done"]
    _, assistente = _mensagens(fabrica, caso_id)
    assert assistente.status == "incompleto"
    assert assistente.conteudo == {"analise": None, "markdown": None, "fontes": []}


def test_pergunta_incompleta(ana: TestClient, caso_id: int, fabrica):
    _usar_llm(ana, FakeLLM([_final("Resposta cortada", stop="max_tokens")]))

    eventos = _eventos(_enviar(ana, caso_id, "Pergunta?").text)

    assert "erro" not in _tipos(eventos) and _tipos(eventos)[-1] == "done"
    assert _mensagens(fabrica, caso_id)[1].status == "incompleto"


def test_aprofundado_usa_modelo_aprofundado(ana: TestClient, caso_id: int, fabrica):
    llm = FakeLLM([_final("Ok.")])
    _usar_llm(ana, llm)

    _enviar(ana, caso_id, "Pergunta?", aprofundado=True)

    assert llm.requisicoes[0].modelo == "claude-sonnet-5-5"
    assert _mensagens(fabrica, caso_id)[1].modelo == "claude-sonnet-5-5"


def test_citacao_inventada_fica_nao_fundamentada(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([_final("Conforme o trecho [T999999].")]))

    eventos = _eventos(_enviar(ana, caso_id, "Pergunta?").text)

    citacoes = dict(eventos)["citacoes"]["citacoes"]
    assert citacoes == [
        {"rotulo": "T999999", "selo": "nao_fundamentada", "trecho_id": 999999, "origem": "id"}
    ]


def test_mensagem_longa_422(ana: TestClient, caso_id: int, fabrica):
    llm = FakeLLM([])
    _usar_llm(ana, llm)

    r = _enviar(ana, caso_id, "x" * 20_001)

    assert r.status_code == 422
    assert r.json()["detail"] == "Mensagem muito longa (máx. 20.000 caracteres)."
    assert llm.requisicoes == []
    assert _mensagens(fabrica, caso_id) == []


def test_mensagem_no_limite_e_aceita(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([_final("Ok.")]))
    assert _enviar(ana, caso_id, "x" * 20_000).status_code == 200


def test_texto_vazio_422(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([]))
    assert _enviar(ana, caso_id, "").status_code == 422


def test_caso_alheio_404(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([]))
    ana.post("/api/auth/logout")
    ana.post("/api/auth/registrar", json={"email": "beto@x.com", "senha": SENHA})
    assert _enviar(ana, caso_id, "Pergunta?").status_code == 404


def test_exige_login(cliente_acervo: TestClient):
    assert _enviar(cliente_acervo, 1, "Pergunta?").status_code == 401


def test_sem_api_key_503(ana: TestClient, caso_id: int, fabrica):
    _ajustar(ana, anthropic_api_key=None)

    r = _enviar(ana, caso_id, "Pergunta?")

    assert r.status_code == 503
    assert r.json()["detail"] == "Configure ANTHROPIC_API_KEY para enviar mensagens."
    assert _mensagens(fabrica, caso_id) == []


def test_concorrencia_409(ana: TestClient, caso_id: int, fabrica):
    llm = LLMBloqueado([_final("Primeira."), _final("Nunca usada.")], bloquear_na=1)
    _usar_llm(ana, llm)

    with ana.stream(
        "POST", f"/api/casos/{caso_id}/mensagens", json={"texto": "A", "modo": "pergunta"}
    ) as r1:
        assert llm.entrou.wait(ESPERA_MAXIMA)
        r2 = _enviar(ana, caso_id, "B")
        assert r2.status_code == 409
        assert r2.json()["detail"] == "Aguarde a resposta anterior terminar."
        thread = _thread_do_caso(caso_id)
        llm.liberar.set()
        assert _tipos(_eventos(r1.read().decode()))[-1] == "done"
    _terminar(thread)

    assert len(llm.requisicoes) == 1
    assert [m.papel for m in _mensagens(fabrica, caso_id)] == ["usuario", "assistente"]
    # terminado o processamento, o usuário pode enviar de novo
    assert _enviar(ana, caso_id, "C").status_code == 200


def test_desconexao_ainda_grava(
    ana: TestClient, caso_id: int, fabrica, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(servico_mensagens, "INTERVALO_PING", 0.05)
    llm = LLMBloqueado([_ler("CLT", "391-A"), _final("Resposta longa. " * 50)], bloquear_na=2)
    _usar_llm(ana, llm)

    with ana.stream(
        "POST", f"/api/casos/{caso_id}/mensagens", json={"texto": "A", "modo": "pergunta"}
    ) as r:
        # o stream começou (a primeira linha pode ser `status` ou um `: ping`, que aqui é curto)
        assert next(r.iter_lines())
        assert llm.entrou.wait(ESPERA_MAXIMA)
        thread = _thread_do_caso(caso_id)
    # cliente desconectou com o agente ainda esperando o LLM
    # a resposta ainda não está concluída (só o marcador gravado junto do primeiro gasto)
    assert [m.status for m in _mensagens(fabrica, caso_id)[1:]] == ["erro"]

    llm.liberar.set()
    _terminar(thread)

    usuario, assistente = _mensagens(fabrica, caso_id)
    assert assistente.status == "ok" and assistente.custo_usd > 0
    assert [u.mensagem_id for u in _usos(fabrica)] == [assistente.id] * 2
    # o usuário é liberado para uma nova mensagem
    usuario_id = ana.get("/api/auth/eu").json()["id"]
    assert usuario_id not in ana.app.state.ativos  # type: ignore[attr-defined]


def test_orcamento_estourado(ana: TestClient, caso_id: int, fabrica):
    _ajustar(ana, orcamento_usuario_usd=Decimal(0))
    llm = FakeLLM([])
    _usar_llm(ana, llm)

    eventos = _eventos(_enviar(ana, caso_id, "Pergunta?").text)

    assert _tipos(eventos) == ["erro", "done"]
    assert eventos[0][1] == {
        "codigo": "orcamento",
        "mensagem": "Limite de gasto atingido (US$ 0,00 de US$ 0,00).",
    }
    assert llm.requisicoes == []
    usuario, assistente = _mensagens(fabrica, caso_id)
    assert usuario.conteudo == {"texto": "Pergunta?"}
    assert assistente.status == "erro" and assistente.custo_usd == 0
    assert eventos[1][1]["mensagem_id"] == assistente.id


@pytest.mark.parametrize(
    ("erro", "codigo", "com_custo"),
    [
        (RecusaModelo("recusou", uso=UsoTokens(100, 10)), "recusa", True),
        (
            anthropic.APIConnectionError(
                # o SDK tipa com o httpx que ele próprio vendoriza; em execução só guarda o objeto
                request=httpx.Request("POST", "https://api.invalid")  # pyright: ignore[reportArgumentType]
            ),
            "llm",
            False,
        ),
        (RuntimeError("bug"), "interno", False),
    ],
)
def test_erros_viram_evento_erro(
    ana: TestClient, caso_id: int, fabrica, erro: Exception, codigo: str, com_custo: bool
):
    _usar_llm(ana, LLMQueFalha(erro))

    eventos = _eventos(_enviar(ana, caso_id, "Pergunta?").text)

    assert _tipos(eventos) == ["erro", "done"]
    assert eventos[0][1]["codigo"] == codigo and eventos[0][1]["mensagem"]
    assert "bug" not in eventos[0][1]["mensagem"]
    _, assistente = _mensagens(fabrica, caso_id)
    assert assistente.status == "erro"
    assert assistente.conteudo["erro"] == eventos[0][1]
    usos = _usos(fabrica)
    assert len(usos) == (1 if com_custo else 0)
    assert (assistente.custo_usd > 0) is com_custo
    if com_custo:
        assert usos[0].mensagem_id == assistente.id


def test_atualiza_caso(ana: TestClient, caso_id: int, fabrica):
    antes = ana.get("/api/casos").json()[0]["atualizado_em"]
    _usar_llm(ana, FakeLLM([_final("Ok.")]))
    _enviar(ana, caso_id, "Pergunta?")
    assert ana.get("/api/casos").json()[0]["atualizado_em"] > antes


def test_falha_apos_o_agente_preserva_o_uso(
    ana: TestClient, caso_id: int, fabrica, monkeypatch: pytest.MonkeyPatch
):
    def quebra(*_args: object, **_kw: object):
        raise RuntimeError("bug na verificação")

    monkeypatch.setattr(servico_mensagens, "verificar", quebra)
    _usar_llm(ana, FakeLLM([_final("Resposta.")]))

    eventos = _eventos(_enviar(ana, caso_id, "Pergunta?").text)

    assert _tipos(eventos) == ["delta", "erro", "done"]
    assert eventos[1][1]["codigo"] == "interno"
    _, assistente = _mensagens(fabrica, caso_id)
    assert assistente.status == "erro" and assistente.custo_usd > 0
    assert assistente.conteudo["erro"] == eventos[1][1]
    assert [u.mensagem_id for u in _usos(fabrica)] == [assistente.id]
    assert eventos[2][1]["mensagem_id"] == assistente.id


def test_liberacao_tardia_nao_derruba_reserva_nova():
    ativos = servico_mensagens.Ativos()
    primeira = ativos.reservar(1, 10)
    assert primeira is not None and ativos.reservar(1, 11) is None
    ativos.liberar(1, primeira)
    segunda = ativos.reservar(1, 10)
    assert segunda is not None
    ativos.liberar(1, primeira)  # limpeza tardia do primeiro trabalho
    assert 1 in ativos and ativos.reservar(1, 10) is None
    ativos.liberar(1, segunda)
    assert 1 not in ativos


def test_ativos_sabe_o_caso_em_andamento():
    ativos = servico_mensagens.Ativos()
    token = ativos.reservar(1, 7)
    assert token is not None
    assert ativos.caso_ativo(1, 7)
    assert not ativos.caso_ativo(1, 8) and not ativos.caso_ativo(2, 7)
    ativos.liberar(1, token)
    assert not ativos.caso_ativo(1, 7)


def test_seguimento_reaproveita_id_do_historico(
    ana: TestClient, caso_id: int, fabrica: sessionmaker[Session]
):
    id_clt = _id_trecho(fabrica, URN_CLT, "art. 391-a")
    _usar_llm(ana, FakeLLM([_ler("CLT", "391-A"), _final(f"Há estabilidade [T{id_clt}].")]))
    _enviar(ana, caso_id, "Gestante tem estabilidade?")
    # a resposta de seguimento cita o mesmo id sem buscar de novo
    _usar_llm(ana, FakeLLM([_final(f"Sim, desde a confirmação da gravidez [T{id_clt}].")]))

    eventos = _eventos(_enviar(ana, caso_id, "E no contrato de experiência?").text)

    [citacao] = dict(eventos)["citacoes"]["citacoes"]
    assert (citacao["trecho_id"], citacao["selo"]) == (id_clt, "verificada")


def test_seguimento_nao_aproveita_id_nao_fundamentado(ana: TestClient, caso_id: int):
    _usar_llm(ana, FakeLLM([_final("Conforme o trecho [T999999].")]))
    _enviar(ana, caso_id, "Pergunta?")
    _usar_llm(ana, FakeLLM([_final("Repito o trecho [T999999].")]))

    eventos = _eventos(_enviar(ana, caso_id, "E agora?").text)

    [citacao] = dict(eventos)["citacoes"]["citacoes"]
    assert citacao["selo"] == "nao_fundamentada"


def test_caso_verifica_marcador_em_teses_possiveis(
    ana: TestClient, caso_id: int, fabrica: sessionmaker[Session]
):
    id_adct = _id_trecho(fabrica, URN_CF, "adct:art. 10")
    analise = {
        "fatos_relevantes": ["Empregada dispensada grávida."],
        "questoes_juridicas": [],
        "teses_possiveis": [f"Reintegração pela estabilidade [T{id_adct}]."],
        "riscos_e_contrapontos": [],
        "informacoes_faltantes": [],
        "proximos_passos": [],
    }
    _usar_llm(ana, FakeLLM([_ler("ADCT", "10"), _final(json.dumps(analise))]))

    eventos = _eventos(_enviar(ana, caso_id, "Relato.", modo="caso").text)

    [citacao] = dict(eventos)["citacoes"]["citacoes"]
    assert (citacao["trecho_id"], citacao["selo"]) == (id_adct, "verificada")


def test_excluir_caso_durante_a_resposta_409(ana: TestClient, caso_id: int, fabrica):
    llm = LLMBloqueado([_final("Primeira.")], bloquear_na=1)
    _usar_llm(ana, llm)
    outro = ana.post("/api/casos", json={"titulo": "Outro"}).json()["id"]

    with ana.stream(
        "POST", f"/api/casos/{caso_id}/mensagens", json={"texto": "A", "modo": "pergunta"}
    ) as r:
        assert llm.entrou.wait(ESPERA_MAXIMA)
        thread = _thread_do_caso(caso_id)
        r_exclusao = ana.delete(f"/api/casos/{caso_id}")
        assert r_exclusao.status_code == 409
        assert r_exclusao.json()["detail"] == (
            "Aguarde a resposta terminar antes de excluir o caso."
        )
        # outro caso do mesmo usuário pode ser excluído
        assert ana.delete(f"/api/casos/{outro}").status_code == 204
        llm.liberar.set()
        r.read()
    _terminar(thread)

    assert ana.delete(f"/api/casos/{caso_id}").status_code == 204
    # o uso continua registrado, agora sem a mensagem
    assert [u.mensagem_id for u in _usos(fabrica)] == [None]


def test_caso_apagado_no_meio_ainda_registra_o_uso(ana: TestClient, caso_id: int, fabrica):
    llm = LLMBloqueado([_ler("CLT", "391-A"), _final("Resposta.")], bloquear_na=2)
    _usar_llm(ana, llm)

    with ana.stream(
        "POST", f"/api/casos/{caso_id}/mensagens", json={"texto": "A", "modo": "pergunta"}
    ) as r:
        assert llm.entrou.wait(ESPERA_MAXIMA)
        thread = _thread_do_caso(caso_id)
        with fabrica() as s:  # exclusão por fora da API (que responderia 409)
            s.execute(delete(Caso).where(Caso.id == caso_id))
            s.commit()
        llm.liberar.set()
        r.read()
    _terminar(thread)

    usos = _usos(fabrica)
    assert len(usos) == 2 and all(u.custo_usd > 0 for u in usos)
    assert [u.mensagem_id for u in usos] == [None, None]
    usuario_id = ana.get("/api/auth/eu").json()["id"]
    assert usuario_id not in ana.app.state.ativos  # type: ignore[attr-defined]
