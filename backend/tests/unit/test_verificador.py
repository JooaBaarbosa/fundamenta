from dataclasses import replace
from typing import cast

from fundamenta.apelidos import RefNorma, normalizar_nome
from fundamenta.citations.extrator import RefLei
from fundamenta.citations.verificador import (
    CitacaoVerificada,
    RelatorioCitacoes,
    ResolvedorAcervo,
    Selo,
    ids_citados,
    verificar,
)
from fundamenta.retrieval.busca import Acervo
from fundamenta.retrieval.tipos import TrechoRecuperado

URN_CPC = "urn:lex:br:federal:lei:2015-03-16;13105"
URN_CLT = "urn:lex:br:federal:decreto-lei:1943-05-01;5452"
URN_ADCT = "urn:lex:br:federal:constituicao:1988-10-05;1988"
URN_ANTIGA = "urn:lex:br:federal:lei:1990-01-01;1000"
URN_JUR = "jur:tst:sumula:331"

APELIDOS = {
    normalizar_nome("CPC"): RefNorma(URN_CPC, None, "CPC"),
    normalizar_nome("CLT"): RefNorma(URN_CLT, None, "CLT"),
    normalizar_nome("ADCT"): RefNorma(URN_ADCT, "adct", "ADCT"),
    normalizar_nome("Lei Antiga"): RefNorma(URN_ANTIGA, None, "Lei Antiga"),
    normalizar_nome("Fantasma"): RefNorma("urn:lex:br:federal:lei:2000-01-01;1", None, "Fantasma"),
}


def _trecho(id: int, urn: str, chave: str, revogado: bool = False) -> TrechoRecuperado:
    return TrechoRecuperado(
        id=id,
        norma_urn=urn,
        titulo_norma="Norma",
        rotulo=chave.title(),
        rotulo_chave=chave,
        caminho="",
        texto="texto",
        revogado=revogado,
        fonte_url="",
        tipo_fonte="legislacao",
        tribunal=None,
    )


class ResolvedorFalso:
    def __init__(self) -> None:
        self.trechos = [
            _trecho(1, URN_CPC, "art. 335"),
            _trecho(2, URN_CLT, "art. 7"),
            _trecho(3, URN_CLT, "art. 8", revogado=True),
            _trecho(4, URN_ADCT, "adct:art. 10"),
            _trecho(5, URN_JUR, "integral"),
            _trecho(6, URN_CPC, "art. 100"),
        ]
        self.normas = {URN_CPC, URN_CLT, URN_ADCT, URN_ANTIGA, URN_JUR}
        self.normas_revogadas = {URN_ANTIGA}
        self.leis: dict[tuple[str, str, int | None], str] = {("lei", "13105", 2015): URN_CPC}

    def existe_norma(self, urn: str) -> bool:
        return urn in self.normas

    def revogada(self, urn: str) -> bool:
        return urn in self.normas_revogadas

    def urn_por_numero(self, ref: RefLei) -> str | None:
        return self.leis.get((ref.tipo, ref.numero, ref.ano))

    def buscar_por_chave(self, urn: str, rotulo_chave: str) -> TrechoRecuperado | None:
        for t in self.trechos:
            if t.norma_urn == urn and t.rotulo_chave == rotulo_chave:
                return t
        return None

    def trecho(self, id: int) -> TrechoRecuperado | None:
        return next((t for t in self.trechos if t.id == id), None)


def _verificar(texto: str, recuperados: set[int]) -> RelatorioCitacoes:
    return verificar([texto], recuperados, ResolvedorFalso(), APELIDOS)


def _selos(rel: RelatorioCitacoes) -> list[str]:
    return [c.selo for c in rel.citacoes]


def test_resolvedor_acervo_e_satisfeito_por_acervo() -> None:
    # Verificado pelo pyright: se o Protocol e o Acervo divergirem, a atribuição falha.
    _r: ResolvedorAcervo = cast(Acervo, None)
    _f: ResolvedorAcervo = ResolvedorFalso()
    assert _r is None and _f is not None


def test_ids_citados_colchetes_e_aspas_sem_repeticao() -> None:
    assert ids_citados('Veja [T12], "T7" e [T12] de novo; também [T3].') == [12, 7, 3]
    assert ids_citados("sem ids, T e [Tx]") == []


def test_id_fora_dos_recuperados_nao_fundamentada() -> None:
    rel = _verificar("Conforme [T1].", set())
    assert _selos(rel) == ["nao_fundamentada"]
    assert rel.citacoes[0].origem == "id"
    assert rel.citacoes[0].trecho_id == 1


def test_id_recuperado_revogado_revogada() -> None:
    rel = _verificar("Conforme [T3].", {3})
    assert _selos(rel) == ["revogada"]


def test_id_recuperado_vigente_verificada() -> None:
    rel = _verificar("Conforme [T1].", {1})
    assert _selos(rel) == ["verificada"]
    assert rel.citacoes[0].rotulo == "Norma, Art. 335"


def test_texto_norma_sem_artigo_verificada() -> None:
    assert _selos(_verificar("Aplica-se o CPC.", set())) == ["verificada"]


def test_texto_norma_sem_artigo_revogada_se_norma_revogada() -> None:
    assert _selos(_verificar("Aplica-se a Lei Antiga.", set())) == ["revogada"]


def test_texto_urn_inexistente_fora_do_acervo() -> None:
    assert _selos(_verificar("Veja o art. 1 da Fantasma.", set())) == ["fora_do_acervo"]
    assert _selos(_verificar("Veja a Lei 9999/2001.", set())) == ["fora_do_acervo"]


def test_texto_lei_por_numero_resolve() -> None:
    rel = _verificar("Art. 335 da Lei 13.105/2015.", {1})
    assert _selos(rel) == ["verificada"]


def test_texto_artigo_inexistente_nao_fundamentada() -> None:
    assert _selos(_verificar("Art. 999 do CPC.", {1})) == ["nao_fundamentada"]


def test_texto_artigo_revogado_revogada() -> None:
    assert _selos(_verificar("Art. 8 da CLT.", {3})) == ["revogada"]


def test_texto_artigo_vigente_recuperado_verificada() -> None:
    rel = _verificar("Art. 335 do CPC.", {1})
    assert _selos(rel) == ["verificada"]
    assert rel.citacoes[0].origem == "texto"
    assert rel.citacoes[0].trecho_id == 1
    assert rel.citacoes[0].rotulo == "Art. 335 do CPC"


def test_texto_artigo_vigente_nao_recuperado_nao_fundamentada() -> None:
    assert _selos(_verificar("Art. 335 do CPC.", {2})) == ["nao_fundamentada"]


def test_texto_artigo_com_segmento_usa_chave_do_segmento() -> None:
    assert _selos(_verificar("Art. 10 do ADCT.", {4})) == ["verificada"]


def test_texto_jurisprudencia() -> None:
    assert _selos(_verificar("Súmula 331 do TST.", {5})) == ["verificada"]
    assert _selos(_verificar("Súmula 331 do TST.", set())) == ["nao_fundamentada"]
    assert _selos(_verificar("Súmula 999 do TST.", {5})) == ["fora_do_acervo"]


def test_texto_sem_norma_e_ignorado() -> None:
    assert _verificar("Conforme o art. 5º.", set()).citacoes == []


def test_deduplicacao_por_trecho_e_por_urn_artigo() -> None:
    rel = _verificar("Art. 999 do CPC e art. 999 do CPC.", {1})
    assert len(rel.citacoes) == 1
    rel = _verificar("Art. 335 do CPC e art. 335 do CPC.", {1})
    assert len(rel.citacoes) == 1


def test_mesma_fonte_por_id_e_texto_mantem_origem_id() -> None:
    rel = _verificar("Art. 335 do CPC [T1].", {1})
    assert len(rel.citacoes) == 1
    assert rel.citacoes[0].origem == "id"
    rel = _verificar("[T1] e depois art. 335 do CPC.", {1})
    assert len(rel.citacoes) == 1
    assert rel.citacoes[0].origem == "id"


def test_varios_textos() -> None:
    rel = verificar(["[T1]", "Art. 7 da CLT."], {1, 2}, ResolvedorFalso(), APELIDOS)
    assert _selos(rel) == ["verificada", "verificada"]


def _rel(*selos: Selo) -> RelatorioCitacoes:
    base = CitacaoVerificada("x", "verificada", None, "id")
    return RelatorioCitacoes([replace(base, selo=s, rotulo=str(i)) for i, s in enumerate(selos)])


def test_resumo_formatos() -> None:
    assert (
        _rel("verificada", "verificada", "nao_fundamentada").resumo()
        == "3 citações · 2 verificadas · 1 não fundamentada"
    )
    onze: list[Selo] = ["verificada"] * 11
    assert _rel(*onze, "revogada").resumo() == "12 citações · 11 verificadas · 1 revogada"
    assert _rel("fora_do_acervo").resumo() == "1 citação · 1 fora do acervo"
    assert (
        _rel("verificada", "revogada", "revogada", "fora_do_acervo", "fora_do_acervo").resumo()
        == "5 citações · 1 verificada · 2 revogadas · 2 fora do acervo"
    )
    assert _rel("nao_fundamentada", "nao_fundamentada").resumo() == (
        "2 citações · 2 não fundamentadas"
    )
    assert _rel().resumo() == "0 citações"


def test_contagem_tem_todos_os_selos() -> None:
    c = _rel("verificada", "revogada").contagem
    assert c == {"verificada": 1, "revogada": 1, "fora_do_acervo": 0, "nao_fundamentada": 0}
