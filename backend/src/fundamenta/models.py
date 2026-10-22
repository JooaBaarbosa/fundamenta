"""Modelos do banco: schema `acervo` (normas e trechos) e schema `app` (usuários, casos, uso)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Papel = Literal["usuario", "assistente"]
Modo = Literal["pergunta", "caso"]
StatusMensagem = Literal["ok", "erro", "incompleto"]


class Base(DeclarativeBase):
    pass


class Norma(Base):
    __tablename__ = "normas"
    __table_args__ = {"schema": "acervo"}

    urn: Mapped[str] = mapped_column(String, primary_key=True)
    titulo: Mapped[str] = mapped_column(Text)
    tipo: Mapped[str] = mapped_column(String)
    numero: Mapped[str | None] = mapped_column(String)
    data: Mapped[date | None] = mapped_column(Date)
    ementa: Mapped[str | None] = mapped_column(Text)
    esfera: Mapped[str | None] = mapped_column(String)
    uf: Mapped[str | None] = mapped_column(String)
    tribunal: Mapped[str | None] = mapped_column(String)
    revogada: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    fonte_url: Mapped[str | None] = mapped_column(Text)
    caminho_arquivo: Mapped[str | None] = mapped_column(Text)


class Trecho(Base):
    __tablename__ = "trechos"
    __table_args__ = (
        UniqueConstraint("norma_urn", "rotulo_chave", "parte", name="uq_trecho_norma_rotulo_parte"),
        Index("ix_trechos_tsv", "tsv", postgresql_using="gin"),
        {"schema": "acervo"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    norma_urn: Mapped[str] = mapped_column(
        ForeignKey("acervo.normas.urn", ondelete="CASCADE"), index=True
    )
    rotulo: Mapped[str] = mapped_column(String)
    rotulo_chave: Mapped[str] = mapped_column(String)
    parte: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ordem: Mapped[int] = mapped_column(Integer)
    caminho: Mapped[str] = mapped_column(Text)
    texto: Mapped[str] = mapped_column(Text)
    revogado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    hash: Mapped[str] = mapped_column(String)
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('acervo.pt', caminho || ' ' || texto)", persisted=True),
    )


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, unique=True)
    senha_hash: Mapped[str] = mapped_column(String)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Caso(Base):
    __tablename__ = "casos"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("app.usuarios.id", ondelete="CASCADE"), index=True
    )
    titulo: Mapped[str] = mapped_column(String)
    arquivado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Mensagem(Base):
    __tablename__ = "mensagens"
    __table_args__ = (
        CheckConstraint("papel IN ('usuario', 'assistente')", name="ck_mensagem_papel"),
        CheckConstraint("modo IN ('pergunta', 'caso')", name="ck_mensagem_modo"),
        CheckConstraint("status IN ('ok', 'erro', 'incompleto')", name="ck_mensagem_status"),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    caso_id: Mapped[int] = mapped_column(ForeignKey("app.casos.id", ondelete="CASCADE"), index=True)
    papel: Mapped[Papel] = mapped_column(String)
    modo: Mapped[Modo] = mapped_column(String)
    conteudo: Mapped[Any] = mapped_column(JSONB)
    citacoes: Mapped[Any | None] = mapped_column(JSONB)
    modelo: Mapped[str | None] = mapped_column(String)
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tokens_saida: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    custo_usd: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), default=Decimal(0), server_default="0"
    )
    status: Mapped[StatusMensagem] = mapped_column(String, default="ok", server_default="ok")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UsoLLM(Base):
    __tablename__ = "uso_llm"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("app.usuarios.id", ondelete="SET NULL"), index=True
    )
    mensagem_id: Mapped[int | None] = mapped_column(
        ForeignKey("app.mensagens.id", ondelete="SET NULL")
    )
    modelo: Mapped[str] = mapped_column(String)
    tokens_entrada: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tokens_saida: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tokens_cache_leitura: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    tokens_cache_escrita: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    custo_usd: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), default=Decimal(0), server_default="0"
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
