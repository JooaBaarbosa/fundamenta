import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from fundamenta.models import Base, Norma, Trecho

pytestmark = pytest.mark.integration


def _norma(urn: str = "urn:lex:br:federal:lei:2000;1") -> Norma:
    return Norma(urn=urn, titulo="Lei X", tipo="lei")


def _trecho(urn: str, chave: str = "art-1", parte: int = 0, texto: str = "texto") -> Trecho:
    return Trecho(
        norma_urn=urn,
        rotulo="Art. 1º",
        rotulo_chave=chave,
        parte=parte,
        ordem=1,
        caminho="Lei X > Art. 1º",
        texto=texto,
        hash="h",
    )


def test_schemas_extensoes_e_configuracao_de_busca(engine: Engine):
    with engine.connect() as c:
        schemas = set(
            c.execute(text("SELECT schema_name FROM information_schema.schemata")).scalars()
        )
        extensoes = set(c.execute(text("SELECT extname FROM pg_extension")).scalars())
        config = c.execute(
            text(
                "SELECT count(*) FROM pg_ts_config c JOIN pg_namespace n ON n.oid = c.cfgnamespace "
                "WHERE n.nspname = 'acervo' AND c.cfgname = 'pt'"
            )
        ).scalar_one()
    assert {"app", "acervo"} <= schemas
    assert {"vector", "unaccent"} <= extensoes
    assert config == 1


def test_tabelas_do_modelo_existem_no_banco(engine: Engine):
    insp = inspect(engine)
    for tabela in Base.metadata.tables.values():
        assert insp.has_table(tabela.name, schema=tabela.schema), tabela.fullname


def test_busca_textual_ignora_acento(sessao: Session):
    sessao.add(_norma())
    sessao.flush()
    sessao.add(_trecho("urn:lex:br:federal:lei:2000;1", texto="Usucapião especial urbana"))
    sessao.commit()
    achados = sessao.execute(
        text(
            "SELECT count(*) FROM acervo.trechos "
            "WHERE tsv @@ websearch_to_tsquery('acervo.pt', 'usucapiao')"
        )
    ).scalar_one()
    assert achados == 1


def test_trecho_duplicado_viola_unicidade(sessao: Session):
    urn = "urn:lex:br:federal:lei:2000;1"
    sessao.add(_norma(urn))
    sessao.flush()
    sessao.add_all([_trecho(urn), _trecho(urn)])
    with pytest.raises(IntegrityError):
        sessao.flush()
    sessao.rollback()


def test_sessao_esvazia_tabelas_entre_testes(sessao: Session):
    assert sessao.query(Norma).count() == 0


def test_sessao_remove_tabelas_de_embedding(engine: Engine, sessao: Session):
    sessao.execute(text("CREATE TABLE acervo.emb_teste (id int)"))
    sessao.commit()
    sessao.close()
    from _db import truncar

    truncar(engine)
    with engine.connect() as c:
        resto = c.execute(
            text("SELECT count(*) FROM pg_tables WHERE tablename = 'emb_teste'")
        ).scalar_one()
    assert resto == 0
