from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from fundamenta.budget.medidor import Medidor, OrcamentoExcedido, ResumoUso
from fundamenta.config import Settings
from fundamenta.llm.tipos import UsoTokens
from fundamenta.models import UsoLLM, Usuario

pytestmark = pytest.mark.integration

MILHAO = 1_000_000
# Haiku, 1M tokens de saída = US$ 0,50.
MEIO_DOLAR = UsoTokens(0, MILHAO)


def _settings(total: str, usuario: str) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql+psycopg://u:p@h/db",
        jwt_secret="x" * 32,
        orcamento_total_usd=Decimal(total),
        orcamento_usuario_usd=Decimal(usuario),
    )


def _usuario(sessao: Session, email: str) -> int:
    u = Usuario(email=email, senha_hash="x")
    sessao.add(u)
    sessao.commit()
    return u.id


def test_registrar_grava_linha_e_devolve_custo(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    medidor = Medidor(sessao, _settings("5", "1"))

    valor = medidor.registrar(uid, None, "claude-haiku-5-5", UsoTokens(MILHAO, MILHAO, 10, 20))

    # 0,60 + leitura 10 * 0,01/MTok + escrita 20 * 0,125/MTok
    assert valor == Decimal("0.6000026")
    # registrar só faz flush: a linha é visível na mesma sessão, o commit é do chamador.
    linha = sessao.scalars(select(UsoLLM)).one()
    assert linha.usuario_id == uid
    assert linha.modelo == "claude-haiku-5-5"
    assert (linha.tokens_entrada, linha.tokens_saida) == (MILHAO, MILHAO)
    assert (linha.tokens_cache_leitura, linha.tokens_cache_escrita) == (10, 20)
    assert linha.custo_usd == Decimal("0.600003")


def test_registrar_nao_faz_commit(sessao: Session, fabrica: sessionmaker[Session]):
    uid = _usuario(sessao, "a@x.com")
    Medidor(sessao, _settings("5", "1")).registrar(uid, None, "claude-haiku-5-5", MEIO_DOLAR)
    with fabrica() as outra:
        assert outra.scalar(select(func.count()).select_from(UsoLLM)) == 0
    sessao.rollback()
    assert sessao.scalar(select(func.count()).select_from(UsoLLM)) == 0


def test_verificar_passa_abaixo_do_teto(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    medidor = Medidor(sessao, _settings("5", "1"))
    medidor.registrar(uid, None, "claude-haiku-5-5", MEIO_DOLAR)
    medidor.verificar(uid)
    medidor.verificar(None)


def test_verificar_sem_gasto_nao_levanta(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    Medidor(sessao, _settings("5", "1")).verificar(uid)


def test_verificar_levanta_escopo_usuario_ao_atingir_teto(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    medidor = Medidor(sessao, _settings("5", "1"))
    medidor.registrar(uid, None, "claude-haiku-5-5", MEIO_DOLAR)
    medidor.registrar(uid, None, "claude-haiku-5-5", MEIO_DOLAR)  # total = 1,00 = teto

    with pytest.raises(OrcamentoExcedido) as info:
        medidor.verificar(uid)
    assert info.value.escopo == "usuario"


def test_verificar_levanta_escopo_global_com_outro_usuario(sessao: Session):
    a = _usuario(sessao, "a@x.com")
    b = _usuario(sessao, "b@x.com")
    medidor = Medidor(sessao, _settings("1", "5"))
    medidor.registrar(a, None, "claude-haiku-5-5", MEIO_DOLAR)
    medidor.registrar(a, None, "claude-haiku-5-5", MEIO_DOLAR)

    with pytest.raises(OrcamentoExcedido) as info:
        medidor.verificar(b)  # b não gastou nada, mas o global estourou
    assert info.value.escopo == "global"


def test_global_tem_precedencia_sobre_usuario(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    medidor = Medidor(sessao, _settings("1", "1"))
    medidor.registrar(uid, None, "claude-haiku-5-5", UsoTokens(0, 2 * MILHAO))

    with pytest.raises(OrcamentoExcedido) as info:
        medidor.verificar(uid)
    assert info.value.escopo == "global"


def test_uso_de_sistema_conta_so_no_global(sessao: Session):
    uid = _usuario(sessao, "a@x.com")
    medidor = Medidor(sessao, _settings("1", "1"))
    medidor.registrar(None, None, "claude-haiku-5-5", UsoTokens(0, 2 * MILHAO))

    with pytest.raises(OrcamentoExcedido) as info:
        medidor.verificar(None)
    assert info.value.escopo == "global"
    assert medidor.resumo(uid).usado_usuario == Decimal(0)


def test_resumo_soma_por_usuario_e_global(sessao: Session):
    a = _usuario(sessao, "a@x.com")
    b = _usuario(sessao, "b@x.com")
    medidor = Medidor(sessao, _settings("5", "1"))
    medidor.registrar(a, None, "claude-haiku-5-5", MEIO_DOLAR)  # 0,50
    medidor.registrar(a, None, "claude-haiku-5-5", UsoTokens(0, MILHAO // 2))  # 0,25
    medidor.registrar(b, None, "claude-sonnet-5-5", UsoTokens(MILHAO, 0))  # 2,00
    medidor.registrar(None, None, "claude-haiku-5-5", UsoTokens(MILHAO, 0))  # 0,10 (sistema)

    assert medidor.resumo(a) == ResumoUso(
        usado_usuario=Decimal("0.75"),
        teto_usuario=Decimal("1"),
        usado_global=Decimal("2.85"),
        teto_global=Decimal("5"),
    )
    assert medidor.resumo(b).usado_usuario == Decimal("2")
