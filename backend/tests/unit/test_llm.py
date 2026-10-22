from types import SimpleNamespace

import pytest

from fundamenta.llm.claude import montar_parametros, resposta_de_mensagem
from fundamenta.llm.fake import FakeLLM
from fundamenta.llm.tipos import (
    ChamadaFerramenta,
    RecusaModelo,
    RequisicaoLLM,
    RespostaLLM,
    UsoTokens,
)

FERRAMENTAS = [
    {"name": "a", "description": "A", "input_schema": {"type": "object"}},
    {"name": "b", "description": "B", "input_schema": {"type": "object"}},
]


def _req(**kw) -> RequisicaoLLM:
    base = {
        "modelo": "claude-haiku-5-5",
        "sistema": "Você é um assistente.",
        "mensagens": [{"role": "user", "content": "oi"}],
        "ferramentas": FERRAMENTAS,
    }
    return RequisicaoLLM(**{**base, **kw})


def test_parametros_basicos():
    p = montar_parametros(_req())
    assert p["thinking"] == {"type": "adaptive"}
    assert p["model"] == "claude-haiku-5-5"
    assert p["max_tokens"] == 16000
    assert p["output_config"] == {"effort": "medium"}
    assert p["system"] == [
        {"type": "text", "text": "Você é um assistente.", "cache_control": {"type": "ephemeral"}}
    ]
    assert p["tool_choice"] == {"type": "auto"}
    assert "temperature" not in p
    assert "budget_tokens" not in str(p)


def test_parametros_esquema_saida():
    esquema = {"type": "object", "properties": {}, "additionalProperties": False}
    p = montar_parametros(_req(esquema_saida=esquema))
    assert p["output_config"]["format"] == {"type": "json_schema", "schema": esquema}
    assert p["output_config"]["effort"] == "medium"


def test_parametros_sem_esquema_nao_tem_format():
    assert "format" not in montar_parametros(_req())["output_config"]


def test_parametros_sem_ferramentas_permitidas():
    p = montar_parametros(_req(permitir_ferramentas=False))
    assert p["tool_choice"] == {"type": "none"}


def test_ultima_ferramenta_com_cache_e_todas_strict():
    p = montar_parametros(_req())
    assert p["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in p["tools"][0]
    assert all(t["strict"] is True for t in p["tools"])
    assert "cache_control" not in FERRAMENTAS[-1]  # entrada não é mutada


def test_parametros_sem_ferramentas_omite_tools():
    p = montar_parametros(_req(ferramentas=[]))
    assert "tools" not in p
    assert "tool_choice" not in p


def test_fake_llm_entrega_texto_em_pedacos_e_registra():
    texto = "x" * 45
    resp = RespostaLLM(texto, [], "end_turn", UsoTokens(1, 2), [])
    fake = FakeLLM([resp])
    pedacos: list[str] = []
    req = _req()
    assert fake.gerar(req, pedacos.append) is resp
    assert [len(p) for p in pedacos] == [20, 20, 5]
    assert "".join(pedacos) == texto
    assert fake.requisicoes == [req]


def test_fake_llm_roteiro_esgotado():
    with pytest.raises(AssertionError):
        FakeLLM([]).gerar(_req(), lambda _t: None)


class _Bloco:
    def __init__(self, d: dict):
        self._d = d
        self.type = d["type"]
        for k, v in d.items():
            setattr(self, k, v)

    def model_dump(self, **_kw) -> dict:
        return dict(self._d)


def _msg(stop_reason: str, blocos: list[dict], uso: dict):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[_Bloco(b) for b in blocos],
        usage=SimpleNamespace(**uso),
    )


def test_resposta_de_mensagem_mapeia_tudo():
    blocos = [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "text", "text": "Olá"},
        {"type": "tool_use", "id": "t1", "name": "a", "input": {"q": 1}},
    ]
    msg = _msg(
        "tool_use",
        blocos,
        {
            "input_tokens": 10,
            "output_tokens": 5,
            "cache_read_input_tokens": None,
            "cache_creation_input_tokens": 7,
        },
    )
    r = resposta_de_mensagem(msg)
    assert r.texto == "Olá"
    assert r.chamadas == [ChamadaFerramenta("t1", "a", {"q": 1})]
    assert r.stop_reason == "tool_use"
    assert r.uso == UsoTokens(10, 5, 0, 7)
    assert r.conteudo_bruto == blocos


def test_resposta_de_mensagem_recusa_leva_o_uso():
    msg = _msg("refusal", [], {"input_tokens": 12, "output_tokens": 3})
    with pytest.raises(RecusaModelo) as exc:
        resposta_de_mensagem(msg)
    assert exc.value.uso == UsoTokens(12, 3, 0, 0)


def test_recusa_sem_uso():
    assert RecusaModelo("x").uso is None
