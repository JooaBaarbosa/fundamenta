"""Acervo em memória para testes do agente e das ferramentas."""

from fundamenta.apelidos import RefNorma
from fundamenta.citations.extrator import RefLei
from fundamenta.retrieval.tipos import TipoFonte, TrechoRecuperado

URN_CPC = "urn:lex:br:federal:lei:2015-03-16;13105"
URN_CDC = "urn:lex:br:federal:lei:1990-09-11;8078"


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
        self.leituras: list[tuple[str, str]] = []
        self.apelidos = {"cpc": RefNorma(URN_CPC, None, "CPC")}

    def existe_norma(self, urn: str) -> bool:
        return urn in (URN_CPC, URN_CDC)

    def urn_por_numero(self, ref: RefLei) -> str | None:
        return URN_CDC if (ref.tipo, ref.numero) == ("lei", "8078") else None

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
        self.leituras.append((norma, artigo))
        ref = self.apelidos.get(norma.strip().lower())
        urn = ref.urn if ref is not None else norma
        chave = f"art. {artigo.lower().removeprefix('art.').strip()}"
        return next(
            (t for t in self.trechos if t.norma_urn == urn and t.rotulo_chave == chave), None
        )
