"""Utilitários de banco para os testes de integração."""

from sqlalchemy import Engine, text


def truncar(engine: Engine, schemas: tuple[str, ...] = ("app", "acervo")) -> None:
    """Esvazia todas as tabelas dos schemas e remove as tabelas `acervo.emb_*`."""
    with engine.begin() as conexao:
        if "acervo" in schemas:
            embs = conexao.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'acervo' AND tablename LIKE 'emb\\_%'"
                )
            ).scalars()
            for nome in list(embs):
                conexao.execute(text(f'DROP TABLE IF EXISTS acervo."{nome}" CASCADE'))
        tabelas = conexao.execute(
            text("SELECT schemaname, tablename FROM pg_tables WHERE schemaname = ANY(:s)"),
            {"s": list(schemas)},
        ).all()
        if tabelas:
            lista = ", ".join(f'{s}."{t}"' for s, t in tabelas)
            conexao.execute(text(f"TRUNCATE {lista} RESTART IDENTITY CASCADE"))
