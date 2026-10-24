"""Comando `fundamenta-seed`: usuário demo e um caso com análise pré-gravada (custo zero)."""

import copy
import json
from dataclasses import asdict
from decimal import Decimal
from importlib import resources

from sqlalchemy import select
from sqlalchemy.orm import Session

from fundamenta.agent.render import analise_para_markdown, textos_citados
from fundamenta.apelidos import carregar_apelidos
from fundamenta.api.seguranca import hash_senha
from fundamenta.citations.verificador import verificar
from fundamenta.config import get_settings
from fundamenta.db import criar_engine, fabrica_sessao
from fundamenta.embeddings import obter_embedder
from fundamenta.models import Caso, Mensagem, Usuario
from fundamenta.retrieval.busca import Acervo

EMAIL_DEMO = "demo@fundamenta.local"
SENHA_DEMO = "demo-fundamenta"
TITULO_DEMO = "Demonstração: gestante em contrato de experiência"
# títulos que o caso demo já teve; um caso assim é renomeado em vez de duplicado
TITULOS_DEMO_ANTIGOS = ("Gestante \u2014 contrato de experiência",)


class ErroSeed(Exception):
    pass


def _carregar_demo() -> dict:
    bruto = (resources.files("fundamenta.data") / "caso_demo.json").read_text(encoding="utf-8")
    return json.loads(bruto)


def _itens_citados(analise: dict) -> list[dict]:
    itens = [
        i for q in analise["questoes_juridicas"] for i in q["fundamentos"] + q["jurisprudencia"]
    ]
    return itens + analise["riscos_e_contrapontos"]


def _converter_citacoes(analise: dict, acervo: Acervo) -> tuple[dict, list[int]]:
    """Troca `"{urn}#{rotulo_chave}"` por `"T{id}"`; devolve a análise convertida e os ids."""
    convertida = copy.deepcopy(analise)
    ids: dict[int, None] = {}
    for item in _itens_citados(convertida):
        novas = []
        for citacao in item["citacoes"]:
            urn, _, chave = citacao.rpartition("#")
            trecho = acervo.buscar_por_chave(urn, chave)
            if trecho is None:
                raise ErroSeed(
                    f"Citação {citacao!r} do caso demo não está no acervo; "
                    "rode fundamenta-ingest antes."
                )
            ids.setdefault(trecho.id, None)
            novas.append(f"T{trecho.id}")
        item["citacoes"] = novas
    return convertida, list(ids)


def semear(sessao: Session, acervo: Acervo) -> None:
    """Cria o usuário e o caso demo.

    Idempotente pelo usuário demo: um caso demo já existente é mantido, e um com título de
    versão anterior é renomeado em vez de duplicado.
    """
    demo = _carregar_demo()
    analise, ids = _converter_citacoes(demo["analise"], acervo)  # antes de gravar qualquer coisa

    usuario = sessao.scalar(select(Usuario).where(Usuario.email == EMAIL_DEMO))
    if usuario is None:
        usuario = Usuario(email=EMAIL_DEMO, senha_hash=hash_senha(SENHA_DEMO))
        sessao.add(usuario)
        sessao.flush()
    existente = sessao.scalars(
        select(Caso)
        .where(
            Caso.usuario_id == usuario.id,
            Caso.titulo.in_([demo["titulo"], *TITULOS_DEMO_ANTIGOS]),
        )
        .order_by(Caso.id)
    ).first()
    if existente is not None:
        existente.titulo = demo["titulo"]
        sessao.commit()
        return

    caso = Caso(usuario_id=usuario.id, titulo=demo["titulo"])
    sessao.add(caso)
    sessao.flush()
    relatorio = verificar(textos_citados(analise), set(ids), acervo, acervo.apelidos)
    sessao.add_all(
        [
            Mensagem(
                caso_id=caso.id,
                papel="usuario",
                modo="caso",
                conteudo={"texto": demo["mensagem_usuario"]},
            ),
            Mensagem(
                caso_id=caso.id,
                papel="assistente",
                modo="caso",
                conteudo={
                    "analise": analise,
                    "markdown": analise_para_markdown(analise),
                    "fontes": ids,
                },
                citacoes=[asdict(c) for c in relatorio.citacoes],
                custo_usd=Decimal(0),
                status="ok",
            ),
        ]
    )
    sessao.commit()


def main() -> None:
    settings = get_settings()
    engine = criar_engine(settings.database_url)
    try:
        with fabrica_sessao(engine)() as sessao:
            # o embedder só seria carregado numa busca vetorial, que o seed não faz
            acervo = Acervo(sessao, obter_embedder(settings.embedding_model), carregar_apelidos())
            semear(sessao, acervo)
    except ErroSeed as e:
        raise SystemExit(str(e)) from None
    finally:
        engine.dispose()
    print(f"Caso demo pronto. Entre com {EMAIL_DEMO} / {SENHA_DEMO}.")


if __name__ == "__main__":
    main()
