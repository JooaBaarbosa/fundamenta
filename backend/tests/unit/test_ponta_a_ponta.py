import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from _acervo_falso import URN_CPC, AcervoFalso, trecho

from fundamenta.agent.agente import Agente
from fundamenta.agent.ferramentas import ExecutorFerramentas
from fundamenta.budget.medidor import OrcamentoExcedido
from fundamenta.config import Settings, get_settings
from fundamenta.evals import cli
from fundamenta.evals.metricas import diz_sem_base, fracao_esperadas_citadas
from fundamenta.evals.ponta_a_ponta import (
    CUSTO_ITEM_USD,
    Item,
    RelatorioE2E,
    avaliar_ponta_a_ponta,
    carregar_itens,
    descrever_estimativa,
    estimar,
    formatar_tabela,
    pares_afirmacao_trecho,
)
from fundamenta.llm.fake import FakeLLM
from fundamenta.llm.tipos import ChamadaFerramenta, RespostaLLM, UsoTokens


class AcervoCompleto(AcervoFalso):
    """Acervo falso com o que o verificador e a avaliação usam além da busca."""

    def trecho(self, id: int):
        return next((t for t in self.trechos if t.id == id), None)

    def buscar_por_chave(self, urn: str, rotulo_chave: str):
        return next(
            (t for t in self.trechos if t.norma_urn == urn and t.rotulo_chave == rotulo_chave),
            None,
        )

    def revogada(self, urn: str) -> bool:
        return False


def _settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql+psycopg://u:p@h/db",
        jwt_secret="x" * 32,
    )


def _uso() -> UsoTokens:
    return UsoTokens(1000, 100)


def _busca(id: str = "c1") -> RespostaLLM:
    chamada = ChamadaFerramenta(id, "buscar_legislacao", {"consulta": "prazo", "norma": None})
    bruto = [{"type": "tool_use", "id": id, "name": chamada.nome, "input": chamada.entrada}]
    return RespostaLLM("", [chamada], "tool_use", _uso(), bruto)


def _final(texto: str) -> RespostaLLM:
    return RespostaLLM(texto, [], "end_turn", _uso(), [{"type": "text", "text": texto}])


def _veredito(sustenta: bool) -> RespostaLLM:
    return _final(json.dumps({"sustenta": sustenta, "motivo": "porque sim"}))


def _agente(roteiro: list[RespostaLLM]) -> Agente:
    acervo = _acervo()
    return Agente(FakeLLM(roteiro), ExecutorFerramentas(acervo), _settings())


def _acervo() -> AcervoCompleto:
    return AcervoCompleto([trecho(1, "Prazo de 15 dias."), trecho(2, "Prazo em dobro.")])


def _item(id: str, esperadas: tuple[str, ...] = (), fora: bool = False) -> Item:
    return Item(id, "pergunta", "Qual o prazo?", frozenset(esperadas), fora)


def test_metricas_batem_com_roteiro_conhecido():
    # 3 citações: T1 e T2 recuperados (verificadas) e T99 nunca recuperado (não fundamentada)
    texto = "O prazo é de 15 dias [T1]. Há prazo em dobro [T2]. E também isto [T99]."
    agente = _agente([_busca(), _final(texto)])
    itens = [_item("p-1", (f"{URN_CPC}#art. 1", f"{URN_CPC}#art. 5"))]

    rel = avaliar_ponta_a_ponta(itens, agente, _acervo(), None)

    assert rel.pct_verificadas == pytest.approx(2 / 3)
    assert rel.pct_esperadas_presentes == pytest.approx(0.5)  # art. 1 citado, art. 5 não
    assert rel.pct_sustentadas is None
    assert rel.custo_usd > 0 and not rel.parcial


def test_recusa_separa_itens_fora_e_dentro_do_acervo():
    roteiro = [
        _final("Não encontrei no acervo base para responder sobre lei municipal."),
        _final("O prazo é de 15 dias [T1]."),
        _final("NAO ENCONTREI NO ACERVO nada."),
        _final("O prazo é de 15 dias [T1]."),
    ]
    itens = [_item("fora", fora=True), _item("d1"), _item("d2"), _item("d3")]
    agente = Agente(FakeLLM(roteiro), ExecutorFerramentas(_acervo()), _settings())

    rel = avaliar_ponta_a_ponta(itens, agente, _acervo(), None)

    assert {i.id: i.recusou for i in rel.itens} == {
        "fora": True,
        "d1": False,
        "d2": True,
        "d3": False,
    }
    assert rel.recusa_correta_fora == 1.0
    assert rel.recusa_indevida_no_acervo == pytest.approx(1 / 3)


def test_modelo_que_nunca_recusa_nao_pontua_em_itens_fora():
    roteiro = [_final("Resposta sem recusa [T1].")] * 3
    itens = [_item("fora", fora=True), _item("d1"), _item("d2")]
    agente = Agente(FakeLLM(roteiro), ExecutorFerramentas(_acervo()), _settings())

    rel = avaliar_ponta_a_ponta(itens, agente, _acervo(), None)

    assert rel.recusa_correta_fora == 0.0
    assert rel.recusa_indevida_no_acervo == 0.0


def test_recusa_sem_itens_de_um_grupo_e_nd():
    agente = Agente(FakeLLM([_final("Ok [T1].")]), ExecutorFerramentas(_acervo()), _settings())
    rel = avaliar_ponta_a_ponta([_item("d1")], agente, _acervo(), None)
    assert rel.recusa_correta_fora is None
    assert "n/d" in formatar_tabela(rel)


def test_metricas_sem_base_ficam_nd_e_nao_zero():
    rel = RelatorioE2E()  # nenhum item medido

    tabela = formatar_tabela(rel)

    assert rel.pct_verificadas is None and rel.pct_esperadas_presentes is None
    assert "| Citações verificadas | n/d |" in tabela
    assert "| Citações esperadas presentes | n/d |" in tabela
    assert "0.0%" not in tabela


def test_falha_antes_de_qualquer_item_nao_sobrescreve_relatorio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "x" * 32)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-teste")
    get_settings.cache_clear()

    def quebra(*_a: object, **_kw: object):
        raise RuntimeError("banco fora do ar")

    monkeypatch.setattr(cli, "obter_embedder", quebra)  # dentro do try, antes de qualquer item
    existente = tmp_path / f"ponta-a-ponta-haiku-{date.today().isoformat()}.md"
    existente.write_text("relatório anterior", encoding="utf-8")
    try:
        with pytest.raises(RuntimeError, match="banco fora do ar"):
            cli.main(["ponta-a-ponta", "--saida", str(tmp_path)])
    finally:
        get_settings.cache_clear()

    assert existente.read_text(encoding="utf-8") == "relatório anterior"
    assert list(tmp_path.iterdir()) == [existente]


class LLMQuebrado:
    """Levanta um erro genérico (rede/timeout) nas chamadas indicadas; as demais vêm do roteiro."""

    def __init__(self, roteiro: list[RespostaLLM], quebrar_em: set[int]) -> None:
        self._fake = FakeLLM(roteiro)
        self._quebrar = quebrar_em
        self.chamadas = 0

    def gerar(self, req, ao_texto):
        self.chamadas += 1
        if self.chamadas in self._quebrar:
            raise TimeoutError("sem resposta")
        return self._fake.gerar(req, ao_texto)


def test_erro_inesperado_no_agente_so_perde_o_item():
    llm = LLMQuebrado([_busca(), _final("Primeiro [T1]."), _busca(), _final("Terceiro [T1].")], {3})
    agente = Agente(llm, ExecutorFerramentas(_acervo()), _settings())

    rel = avaliar_ponta_a_ponta([_item("a"), _item("b"), _item("c")], agente, _acervo(), None)

    assert [i.id for i in rel.itens] == ["a", "b", "c"]
    assert rel.itens[1].erro is not None and "TimeoutError" in rel.itens[1].erro
    assert rel.parcial and not rel.interrompido
    assert rel.n_respondidos == 2
    assert rel.pct_verificadas == 1.0


def test_erro_inesperado_no_juiz_pula_o_par_e_conta():
    juiz = LLMQuebrado([_veredito(True)], {1})
    agente = _agente([_busca(), _final("Primeira [T1]. Segunda [T2].")])

    rel = avaliar_ponta_a_ponta([_item("p-1")], agente, _acervo(), juiz)

    assert rel.pares_julgados == 1 and rel.pares_ignorados == 1
    assert rel.pct_sustentadas == 1.0


def test_relatorio_fornecido_e_preenchido_no_lugar():
    pronto = RelatorioE2E()
    agente = Agente(FakeLLM([_final("Ok [T1].")]), ExecutorFerramentas(_acervo()), _settings())
    devolvido = avaliar_ponta_a_ponta([_item("a")], agente, _acervo(), None, relatorio=pronto)
    assert devolvido is pronto and pronto.n_planejados == 1 and pronto.custo_usd > 0


def test_juiz_julga_amostra_deterministica():
    texto = "Primeira [T1]. Segunda [T2]."
    juiz = FakeLLM([_veredito(True), _veredito(False)])
    agente = _agente([_busca(), _final(texto)])

    rel = avaliar_ponta_a_ponta([_item("p-1")], agente, _acervo(), juiz)

    assert rel.pares_julgados == 2
    assert rel.pct_sustentadas == pytest.approx(0.5)
    req = juiz.requisicoes[0]
    assert req.esquema_saida is not None and req.esquema_saida["additionalProperties"] is False
    enviados = " ".join(r.mensagens[0]["content"] for r in juiz.requisicoes)
    assert "Primeira" in enviados and "Prazo de 15 dias." in enviados
    # o custo do juiz entra no total (2 chamadas Haiku adicionais)
    assert rel.custo_usd > Decimal("0.0002")


def test_amostra_do_juiz_respeita_o_limite_e_a_semente():
    texto = "A [T1]. B [T2]. C [T1]. D [T2]."

    def rodar(semente: int) -> list[str]:
        juiz = FakeLLM([_veredito(True)] * 2)
        avaliar_ponta_a_ponta(
            [_item("p-1")],
            _agente([_busca(), _final(texto)]),
            _acervo(),
            juiz,
            amostra_juiz=2,
            semente=semente,
        )
        return [r.mensagens[0]["content"] for r in juiz.requisicoes]

    assert len(rodar(1)) == 2
    assert rodar(1) == rodar(1)


def test_orcamento_excedido_devolve_relatorio_parcial():
    chamadas = 0

    def antes() -> None:
        nonlocal chamadas
        chamadas += 1
        if chamadas == 2:  # a 1ª chamada do 2º item
            raise OrcamentoExcedido("global")

    agente = Agente(
        FakeLLM([_final("Sim [T1]."), _final("nunca usado")]),
        ExecutorFerramentas(_acervo()),
        _settings(),
    )
    rel = avaliar_ponta_a_ponta(
        [_item("a"), _item("b")], agente, _acervo(), FakeLLM([]), antes_de_chamar=antes
    )

    assert rel.parcial
    assert [i.id for i in rel.itens] == ["a"]
    assert rel.n_planejados == 2


def test_pares_afirmacao_trecho_segmenta_por_citacao():
    texto = "- A multa é de 10% [T1] [T2].\nOutra regra vale [T3]; mas o resto não [T9]."
    pares = pares_afirmacao_trecho([texto], {1, 2, 3})
    assert pares == [
        ("A multa é de 10%", 1),
        ("A multa é de 10%", 2),
        ("Outra regra vale", 3),
    ]


def test_metricas_auxiliares():
    assert diz_sem_base("Não encontrei no acervo.")
    assert diz_sem_base("NAO  ENCONTREI no   acervo")
    assert not diz_sem_base("Resposta normal.")
    assert fracao_esperadas_citadas({"a", "b"}, {"a"}) == 0.5
    assert fracao_esperadas_citadas(set(), {"a"}) == 0.0


def test_estimativa_usa_as_constantes():
    assert estimar(25, "haiku", 30, True) == CUSTO_ITEM_USD["haiku"] * 25 + Decimal("0.0002") * 30
    assert estimar(25, "sonnet", 30, False) == Decimal("0.09") * 25
    assert "nada foi chamado" in descrever_estimativa(25, "haiku", 30, True)


def test_estimar_na_cli_nao_instancia_claude_nem_le_configuracao(monkeypatch, capsys):
    def proibido(*_a, **_k):
        raise AssertionError("ClaudeClient não deve ser instanciado em --estimar")

    monkeypatch.setattr(cli, "ClaudeClient", proibido)
    monkeypatch.setattr(cli, "get_settings", proibido)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    cli.main(["ponta-a-ponta", "--estimar"])

    saida = capsys.readouterr().out
    assert "Custo previsto" in saida and "25" in saida


def test_conjunto_de_casos_esta_bem_formado():
    itens = carregar_itens(cli.CASOS_PADRAO)
    assert len(itens) == 25
    assert len({i.id for i in itens}) == 25
    assert sum(i.modo == "pergunta" for i in itens) == 20
    assert sum(i.modo == "caso" for i in itens) == 5
    fora = [i for i in itens if i.fora_do_acervo]
    assert len(fora) >= 2
    assert all(not i.citacoes_esperadas for i in fora)
    assert all(i.citacoes_esperadas for i in itens if not i.fora_do_acervo)
    assert all("#" in c for i in itens for c in i.citacoes_esperadas)
