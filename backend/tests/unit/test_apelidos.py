from fundamenta.apelidos import RefNorma, carregar_apelidos, nome_curto, normalizar_nome
from fundamenta.rotulos import URN_CF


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


def test_normalizar_nome():
    assert normalizar_nome("  Código   de Processo Civil. ") == "codigo de processo civil"
    assert normalizar_nome("Lei das S.A.") == normalizar_nome("lei das s.a")


def test_nome_curto_ignora_segmento():
    ap = carregar_apelidos()
    assert nome_curto(URN_CF, ap) == "CF"
    assert nome_curto("urn:lex:br:federal:lei:2015-03-16;13105", ap) == "CPC"
    assert nome_curto("urn:lex:br:inexistente", ap) is None


def test_cobertura_minima_e_apelidos_equivalentes():
    ap = carregar_apelidos()
    assert len({r.urn for r in ap.values()}) >= 40
    assert ap[normalizar_nome("Lei do Inquilinato")] == ap[normalizar_nome("Lei de Locações")]
