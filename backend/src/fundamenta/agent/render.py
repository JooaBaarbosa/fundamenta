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
