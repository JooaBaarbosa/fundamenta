"""Esquema inicial: schemas app e acervo, extensões, busca textual e tabelas.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_AGORA = sa.text("now()")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute("CREATE SCHEMA IF NOT EXISTS app")
    op.execute("CREATE SCHEMA IF NOT EXISTS acervo")
    op.execute("CREATE TEXT SEARCH CONFIGURATION acervo.pt (COPY = portuguese)")
    op.execute(
        "ALTER TEXT SEARCH CONFIGURATION acervo.pt "
        "ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem"
    )

    op.create_table(
        "normas",
        sa.Column("urn", sa.String, primary_key=True),
        sa.Column("titulo", sa.Text, nullable=False),
        sa.Column("tipo", sa.String, nullable=False),
        sa.Column("numero", sa.String),
        sa.Column("data", sa.Date),
        sa.Column("ementa", sa.Text),
        sa.Column("esfera", sa.String),
        sa.Column("uf", sa.String),
        sa.Column("tribunal", sa.String),
        sa.Column("revogada", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("fonte_url", sa.Text),
        sa.Column("caminho_arquivo", sa.Text),
        schema="acervo",
    )
    op.create_table(
        "trechos",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "norma_urn",
            sa.String,
            sa.ForeignKey("acervo.normas.urn", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rotulo", sa.String, nullable=False),
        sa.Column("rotulo_chave", sa.String, nullable=False),
        sa.Column("parte", sa.Integer, nullable=False, server_default="0"),
        sa.Column("ordem", sa.Integer, nullable=False),
        sa.Column("caminho", sa.Text, nullable=False),
        sa.Column("texto", sa.Text, nullable=False),
        sa.Column("revogado", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("hash", sa.String, nullable=False),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR,
            sa.Computed("to_tsvector('acervo.pt', caminho || ' ' || texto)", persisted=True),
        ),
        sa.UniqueConstraint(
            "norma_urn", "rotulo_chave", "parte", name="uq_trecho_norma_rotulo_parte"
        ),
        schema="acervo",
    )
    op.create_index("ix_trechos_norma_urn", "trechos", ["norma_urn"], schema="acervo")
    op.create_index("ix_trechos_tsv", "trechos", ["tsv"], schema="acervo", postgresql_using="gin")

    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("email", sa.String, nullable=False, unique=True),
        sa.Column("senha_hash", sa.String, nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=_AGORA),
        schema="app",
    )
    op.create_table(
        "casos",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "usuario_id",
            sa.Integer,
            sa.ForeignKey("app.usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("titulo", sa.String, nullable=False),
        sa.Column("arquivado", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=_AGORA),
        sa.Column(
            "atualizado_em", sa.DateTime(timezone=True), nullable=False, server_default=_AGORA
        ),
        schema="app",
    )
    op.create_index("ix_casos_usuario_id", "casos", ["usuario_id"], schema="app")
    op.create_table(
        "mensagens",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "caso_id",
            sa.Integer,
            sa.ForeignKey("app.casos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("papel", sa.String, nullable=False),
        sa.Column("modo", sa.String, nullable=False),
        sa.Column("conteudo", postgresql.JSONB, nullable=False),
        sa.Column("citacoes", postgresql.JSONB),
        sa.Column("modelo", sa.String),
        sa.Column("tokens_entrada", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens_saida", sa.Integer, nullable=False, server_default="0"),
        sa.Column("custo_usd", sa.Numeric(10, 6), nullable=False, server_default="0"),
        sa.Column("status", sa.String, nullable=False, server_default="ok"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=_AGORA),
        sa.CheckConstraint("papel IN ('usuario', 'assistente')", name="ck_mensagem_papel"),
        sa.CheckConstraint("modo IN ('pergunta', 'caso')", name="ck_mensagem_modo"),
        sa.CheckConstraint("status IN ('ok', 'erro', 'incompleto')", name="ck_mensagem_status"),
        schema="app",
    )
    op.create_index("ix_mensagens_caso_id", "mensagens", ["caso_id"], schema="app")
    op.create_table(
        "uso_llm",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("app.usuarios.id", ondelete="SET NULL")),
        sa.Column(
            "mensagem_id", sa.Integer, sa.ForeignKey("app.mensagens.id", ondelete="SET NULL")
        ),
        sa.Column("modelo", sa.String, nullable=False),
        sa.Column("tokens_entrada", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens_saida", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens_cache_leitura", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens_cache_escrita", sa.Integer, nullable=False, server_default="0"),
        sa.Column("custo_usd", sa.Numeric(10, 6), nullable=False, server_default="0"),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=_AGORA),
        schema="app",
    )
    op.create_index("ix_uso_llm_usuario_id", "uso_llm", ["usuario_id"], schema="app")


def downgrade() -> None:
    for tabela in ("uso_llm", "mensagens", "casos", "usuarios"):
        op.drop_table(tabela, schema="app")
    op.drop_table("trechos", schema="acervo")
    op.drop_table("normas", schema="acervo")
    op.execute("DROP TEXT SEARCH CONFIGURATION acervo.pt")
    op.execute("DROP SCHEMA acervo")
    op.execute("DROP SCHEMA app")
