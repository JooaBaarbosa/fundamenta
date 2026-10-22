"""Acervo em memória para testes do agente e das ferramentas."""

from fundamenta.retrieval.tipos import TipoFonte, TrechoRecuperado

URN_CPC = "urn:lex:br:federal:lei:2015-03-16;13105"


def trecho(id: int, texto: str = "Texto.", *, revogado: bool = False, **kw) -> TrechoRecuperado:
    base: dict = {
        "id": id,
        "norma_urn": URN_CPC,
        "titulo_norma": "Código de Processo Civil",
        "rotulo": f"Art. {id}",
        "rotulo_chave": f"art. {id}",
        "caminho": f"CPC > Art. {id}",
        "texto": texto,
        "revogado": revogado,
        "fonte_url": "https://exemplo/cpc",
        "tipo_fonte": "legislacao",
        "tribunal": None,
    }
    return TrechoRecuperado(**{**base, **kw})


class AcervoFalso:
    def __init__(self, trechos: list[TrechoRecuperado]) -> None:
        self.trechos = trechos
        self.buscas: list[dict] = []

    def urn_da_norma(self, norma: str) -> str:
        return URN_CPC if norma.strip().upper() == "CPC" else norma.strip()

    def buscar(
        self,
        consulta: str,
        *,
        tipo_fonte: TipoFonte | None = None,
        tribunal: str | None = None,
        norma_urn: str | None = None,
    ) -> list[TrechoRecuperado]:
        self.buscas.append(
            {
                "consulta": consulta,
                "tipo_fonte": tipo_fonte,
                "tribunal": tribunal,
                "norma_urn": norma_urn,
            }
        )
        return [
            t
            for t in self.trechos
            if (tipo_fonte is None or t.tipo_fonte == tipo_fonte)
            and (tribunal is None or t.tribunal == tribunal)
            and (norma_urn is None or t.norma_urn == norma_urn)
        ]

    def ler_artigo(self, norma: str, artigo: str) -> TrechoRecuperado | None:
        urn = self.urn_da_norma(norma)
        chave = f"art. {artigo.lower().removeprefix('art.').strip()}"
        return next(
            (t for t in self.trechos if t.norma_urn == urn and t.rotulo_chave == chave), None
        )
