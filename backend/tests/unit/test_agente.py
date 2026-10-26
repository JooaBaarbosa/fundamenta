import json

import pytest
from _acervo_falso import AcervoFalso, trecho

from fundamenta.agent.agente import Agente, ErroAgente, Modo, ResultadoAgente
from fundamenta.agent.ferramentas import DEFINICOES, ExecutorFerramentas
from fundamenta.agent.prompts import ESQUEMA_ANALISE, SISTEMA_CASO, SISTEMA_PERGUNTA
from fundamenta.budget.medidor import OrcamentoExcedido
from fundamenta.config import Settings
from fundamenta.llm.fake import FakeLLM
from fundamenta.llm.tipos import ChamadaFerramenta, RecusaModelo, RespostaLLM, UsoTokens

AVISO_LIMITE = "Limite de buscas atingido. Conclua com o que já foi encontrado."

ANALISE = {
    "fatos_relevantes": ["Fato."],
    "questoes_juridicas": [
        {
            "questao": "Qual o prazo para contestar?",
            "fundamentos": [{"afirmacao": "São 15 dias.", "citacoes": ["T1"]}],
            "jurisprudencia": [],
        }
    ],
    "teses_possiveis": [],
    "riscos_e_contrapontos": [],
    "informacoes_faltantes": [],
    "proximos_passos": [],
}


def _settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql+psycopg://u:p@h/db",
        jwt_secret="x" * 32,
    )


def _uso() -> UsoTokens:
    return UsoTokens(10, 5)


def _busca(consulta: str = "prazo contestação", id: str = "c1", stop: str = "tool_use"):
    chamada = ChamadaFerramenta(id, "buscar_legislacao", {"consulta": consulta, "norma": None})
    bruto = [{"type": "tool_use", "id": id, "name": chamada.nome, "input": chamada.entrada}]
    return RespostaLLM("", [chamada], stop, _uso(), bruto)


def _final(texto: str, stop: str = "end_turn") -> RespostaLLM:
    return RespostaLLM(texto, [], stop, _uso(), [{"type": "text", "text": texto}])


class Registro:
    def __init__(self, falhar_na_chamada: int | None = None) -> None:
        self.eventos: list[tuple[str, dict]] = []
        self.usos: list[tuple[str, UsoTokens]] = []
        self.chamadas = 0
        self._falhar = falhar_na_chamada

    def emitir(self, tipo: str, dados: dict) -> None:
        self.eventos.append((tipo, dados))

    def antes(self) -> None:
        self.chamadas += 1
        if self.chamadas == self._falhar:
            raise OrcamentoExcedido("usuario")

    def apos(self, modelo: str, uso: UsoTokens) -> None:
        self.usos.append((modelo, uso))

    def tipos(self) -> list[str]:
        return [t for t, _ in self.eventos]


def _rodar(
    roteiro: list[RespostaLLM],
    *,
    modo: Modo = "pergunta",
    registro: Registro | None = None,
    aprofundado: bool = False,
    historico: list[dict] | None = None,
    llm=None,
) -> tuple[ResultadoAgente, FakeLLM, Registro]:
    fake = llm or FakeLLM(roteiro)
    reg = registro or Registro()
    acervo = AcervoFalso([trecho(1, "Prazo de 15 dias.")])
    agente = Agente(fake, ExecutorFerramentas(acervo), _settings())
    resultado = agente.executar(
        modo=modo,
        mensagem="Qual o prazo para contestar?",
        historico=historico or [],
        aprofundado=aprofundado,
        emitir=reg.emitir,
        antes_de_chamar=reg.antes,
        apos_chamar=reg.apos,
    )
    return resultado, fake, reg


def test_pergunta_com_uma_busca():
    historico = [{"role": "user", "content": "oi"}, {"role": "assistant", "content": "olá"}]
    texto = "O prazo para contestar é de 15 dias úteis [T1]"
    resultado, fake, reg = _rodar([_busca(), _final(texto)], historico=historico)

    assert resultado.texto is not None and resultado.texto.endswith("[T1]")
    assert resultado.analise is None and not resultado.incompleto
    assert list(resultado.trechos) == [1]

    tipos = reg.tipos()
    assert tipos[:2] == ["status", "fonte"] and set(tipos[2:]) == {"delta"}
    assert reg.eventos[0][1] == {"texto": "buscando: prazo contestação"}
    assert reg.eventos[1][1]["id"] == 1 and reg.eventos[1][1]["caminho"] == "CPC > Art. 1"
    assert "".join(d["texto"] for t, d in reg.eventos if t == "delta") == texto
    assert reg.usos == [("claude-haiku-5-5", _uso())] * 2

    primeira, segunda = fake.requisicoes
    assert primeira.sistema == SISTEMA_PERGUNTA and primeira.esquema_saida is None
    assert primeira.ferramentas == DEFINICOES and primeira.permitir_ferramentas
    assert primeira.mensagens == [
        *historico,
        {"role": "user", "content": "Qual o prazo para contestar?"},
    ]
    assert segunda.mensagens[:3] == primeira.mensagens
    assistente, usuario = segunda.mensagens[3:]
    assert assistente == {"role": "assistant", "content": _busca().conteudo_bruto}
    assert usuario["role"] == "user"
    [resultado_ferramenta] = usuario["content"]
    assert resultado_ferramenta["type"] == "tool_result"
    assert resultado_ferramenta["tool_use_id"] == "c1"
    assert resultado_ferramenta["is_error"] is False
    assert resultado_ferramenta["content"].startswith("[T1] CPC > Art. 1 (vigente)")


def test_varias_chamadas_numa_rodada_um_so_user():
    c1 = ChamadaFerramenta("a", "buscar_legislacao", {"consulta": "prazo", "norma": None})
    c2 = ChamadaFerramenta("b", "ler_artigo", {"norma": "CPC", "artigo": "1"})
    c3 = ChamadaFerramenta("c", "inventada", {})
    rodada = RespostaLLM("", [c1, c2, c3], "tool_use", _uso(), [{"type": "text", "text": "x"}])
    resultado, fake, reg = _rodar([rodada, _final("Ok [T1]")])
    status = [d["texto"] for t, d in reg.eventos if t == "status"]
    assert status == ["buscando: prazo", "lendo: CPC 1"]
    assert reg.tipos().count("fonte") == 1  # o mesmo trecho não é emitido duas vezes
    blocos = fake.requisicoes[1].mensagens[-1]["content"]
    assert [b["tool_use_id"] for b in blocos] == ["a", "b", "c"]
    assert [b["is_error"] for b in blocos] == [False, False, True]
    assert resultado.texto == "Ok [T1]"


def test_texto_de_varias_rodadas_separado():
    rodada = RespostaLLM("Vou pesquisar.", [_busca().chamadas[0]], "tool_use", _uso(), [])
    resultado, _, reg = _rodar([rodada, _final("Resposta [T1]")])
    assert resultado.texto == "Vou pesquisar.\n\nResposta [T1]"
    assert "".join(d["texto"] for t, d in reg.eventos if t == "delta") == resultado.texto


def test_modelo_aprofundado():
    _, fake, reg = _rodar([_final("Sem buscas.")], aprofundado=True)
    assert fake.requisicoes[0].modelo == "claude-sonnet-5-5"
    assert fake.requisicoes[0].effort == "medium"
    assert reg.usos[0][0] == "claude-sonnet-5-5"


def test_limite_de_rodadas():
    roteiro = [_busca(f"consulta {i}", id=f"c{i}") for i in range(8)] + [_final("Concluo [T1]")]
    resultado, fake, _ = _rodar(roteiro)
    assert len(fake.requisicoes) == 9
    assert all(r.permitir_ferramentas for r in fake.requisicoes[:8])
    nona = fake.requisicoes[8]
    assert nona.permitir_ferramentas is False
    assert nona.ferramentas == DEFINICOES
    ultimo = nona.mensagens[-1]
    assert ultimo["role"] == "user"
    assert ultimo["content"][0]["type"] == "tool_result"
    assert ultimo["content"][-1] == {"type": "text", "text": AVISO_LIMITE}
    assert resultado.texto == "Concluo [T1]"
    # a requisição anterior não foi alterada depois de enviada
    assert all(b["type"] == "tool_result" for b in fake.requisicoes[7].mensagens[-1]["content"])


REDIGINDO = ("status", {"texto": "redigindo análise"})


def test_caso_json_valido():
    roteiro = [_busca("a", id="c1"), _busca("b", id="c2"), _final(json.dumps(ANALISE))]
    resultado, fake, reg = _rodar(roteiro, modo="caso")
    assert resultado.analise is not None
    assert resultado.analise["questoes_juridicas"][0]["questao"] == "Qual o prazo para contestar?"
    assert resultado.texto is None and not resultado.incompleto
    assert "delta" not in reg.tipos()
    # uma única vez, antes da 1ª chamada que segue resultados de busca
    assert reg.eventos.count(REDIGINDO) == 1
    assert reg.tipos() == ["status", "fonte", "status", "status"]
    assert reg.eventos[2] == REDIGINDO
    assert all(r.sistema == SISTEMA_CASO for r in fake.requisicoes)
    assert all(r.esquema_saida == ESQUEMA_ANALISE for r in fake.requisicoes)


def test_caso_json_invalido_retenta_uma_vez():
    resultado, fake, reg = _rodar([_final("{quebrado"), _final(json.dumps(ANALISE))], modo="caso")
    assert resultado.analise == ANALISE
    assert len(fake.requisicoes) == 2 and len(reg.usos) == 2
    retentativa = fake.requisicoes[1]
    assert retentativa.permitir_ferramentas is False
    assert retentativa.mensagens[-2] == {
        "role": "assistant",
        "content": [{"type": "text", "text": "{quebrado"}],
    }
    assert retentativa.mensagens[-1]["role"] == "user"
    assert "JSON" in retentativa.mensagens[-1]["content"]
    # sem buscas, o aviso sai antes da retentativa
    assert reg.eventos == [REDIGINDO]

    roteiro = [_busca(), _final("{quebrado"), _final(json.dumps(ANALISE))]
    _, _, reg = _rodar(roteiro, modo="caso")
    assert reg.eventos.count(REDIGINDO) == 1


def test_caso_limite_emite_redigindo_uma_vez():
    roteiro = [_busca(f"c{i}", id=f"c{i}") for i in range(8)] + [_final(json.dumps(ANALISE))]
    resultado, fake, reg = _rodar(roteiro, modo="caso")
    assert resultado.analise == ANALISE and len(fake.requisicoes) == 9
    assert reg.eventos.count(REDIGINDO) == 1

    with pytest.raises(ErroAgente):
        _rodar([_final("{quebrado"), _final("[1, 2")], modo="caso")


def test_orcamento_interrompe():
    reg = Registro(falhar_na_chamada=2)
    fake = FakeLLM([_busca(), _final("nunca")])
    with pytest.raises(OrcamentoExcedido):
        _rodar([], registro=reg, llm=fake)
    assert len(fake.requisicoes) == 1
    assert len(reg.usos) == 1


def test_max_tokens_marca_incompleto():
    resultado, fake, _ = _rodar([_final("Resposta cortada", stop="max_tokens")])
    assert resultado.incompleto and resultado.texto == "Resposta cortada"

    # chamadas parciais com max_tokens não são executadas
    resultado, fake, reg = _rodar([_busca(stop="max_tokens")])
    assert resultado.incompleto and len(fake.requisicoes) == 1
    assert "status" not in reg.tipos() and resultado.trechos == {}

    resultado, _, _ = _rodar([_final('{"fatos', stop="max_tokens")], modo="caso")
    assert resultado.incompleto and resultado.analise is None


class _LLMQueRecusa:
    def gerar(self, req, ao_texto):
        raise RecusaModelo("recusou", uso=UsoTokens(7, 1))


def test_recusa_registra_uso_e_propaga():
    reg = Registro()
    with pytest.raises(RecusaModelo):
        _rodar([], registro=reg, llm=_LLMQueRecusa())
    assert reg.usos == [("claude-haiku-5-5", UsoTokens(7, 1))]
