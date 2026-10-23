"""Conversão da análise estruturada de caso em Markdown."""

_NADA = "_Nada a registrar._"


def _citacao(id_: str) -> str:
    limpo = id_.strip().strip("[]").strip()
    return f"[{limpo if limpo.startswith('T') else 'T' + limpo}]"


def _lista(itens: list[str]) -> list[str]:
    return [f"- {i}" for i in itens] or [_NADA]


def _citados(itens: list[dict], campo: str) -> list[str]:
    """Itens `{campo, citacoes}`; as citações vão ao fim de cada afirmação."""
    linhas = [f"- {i[campo]}{''.join(f' {_citacao(c)}' for c in i['citacoes'])}" for i in itens]
    return linhas or [_NADA]


def _secao(titulo: str, corpo: list[str], nivel: int = 2) -> list[str]:
    return [f"{'#' * nivel} {titulo}", "", *corpo, ""]


def textos_citados(analise: dict) -> list[str]:
    """Todos os textos da análise, na ordem do Markdown, para o verificador de citações.

    Itens com campo `citacoes` levam seus ids `[T…]` ao fim; os demais (fatos, questões,
    teses, informações faltantes, próximos passos) vão como estão, para que citações escritas
    no próprio texto também recebam selo.
    """
    itens: list[tuple[str, list[str]]] = [(f, []) for f in analise["fatos_relevantes"]]
    for questao in analise["questoes_juridicas"]:
        itens.append((questao["questao"], []))
        itens += [(i["afirmacao"], i["citacoes"]) for i in questao["fundamentos"]]
        itens += [(i["tese"], i["citacoes"]) for i in questao["jurisprudencia"]]
    itens += [(t, []) for t in analise["teses_possiveis"]]
    itens += [(i["texto"], i["citacoes"]) for i in analise["riscos_e_contrapontos"]]
    itens += [(t, []) for t in analise["informacoes_faltantes"]]
    itens += [(t, []) for t in analise["proximos_passos"]]
    return [" ".join([texto, *(_citacao(c) for c in citacoes)]) for texto, citacoes in itens]


def textos_da_resposta(modo: str, texto: str | None, analise: dict | None) -> list[str]:
    """Textos cujas citações o verificador confere: o texto (pergunta) ou os itens da análise."""
    if modo == "pergunta":
        return [texto or ""]
    return textos_citados(analise) if analise is not None else []


def analise_para_markdown(analise: dict) -> str:
    linhas = _secao("Fatos relevantes", _lista(analise["fatos_relevantes"]))
    for n, questao in enumerate(analise["questoes_juridicas"], start=1):
        linhas += [f"## Questão {n} — {questao['questao']}", ""]
        linhas += _secao("Fundamentos", _citados(questao["fundamentos"], "afirmacao"), 3)
        linhas += _secao("Jurisprudência", _citados(questao["jurisprudencia"], "tese"), 3)
    linhas += _secao("Teses possíveis", _lista(analise["teses_possiveis"]))
    linhas += _secao("Riscos e contrapontos", _citados(analise["riscos_e_contrapontos"], "texto"))
    linhas += _secao("Informações faltantes", _lista(analise["informacoes_faltantes"]))
    linhas += _secao("Próximos passos", _lista(analise["proximos_passos"]))
    return "\n".join(linhas)
