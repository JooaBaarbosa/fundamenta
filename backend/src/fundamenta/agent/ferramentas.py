"""Ferramentas do agente: definições (strict) e execução sobre o acervo."""

from collections.abc import Mapping
from typing import Protocol

from fundamenta.apelidos import RefNorma, normalizar_nome
from fundamenta.citations.extrator import RefLei, extrair_citacoes
from fundamenta.llm.tipos import ChamadaFerramenta
from fundamenta.retrieval.tipos import TipoFonte, TrechoRecuperado

TRIBUNAIS = ["STF", "STJ", "TST", "TNU"]
NENHUM_RESULTADO = "Nenhum resultado no acervo para esta busca."
_MAX_CHARS_BUSCA = 1200

_TEXTO = {"type": "string"}


def _anulavel(esquema: dict, descricao: str) -> dict:
    # strict: todo parâmetro é obrigatório; o opcional aceita null
    return {"description": descricao, "anyOf": [esquema, {"type": "null"}]}


def _entrada(propriedades: dict) -> dict:
    return {
        "type": "object",
        "properties": propriedades,
        "required": list(propriedades),
        "additionalProperties": False,
    }


DEFINICOES: list[dict] = [
    {
        "name": "buscar_legislacao",
        "description": (
            "Busca trechos de leis federais no acervo (até 8 artigos). Cada resultado traz o id "
            "[T<n>] para citação, a localização na norma e se está vigente ou REVOGADO; o texto "
            "vem truncado (use ler_artigo para o texto integral)."
        ),
        "input_schema": _entrada(
            {
                "consulta": {
                    "type": "string",
                    "description": "Termos jurídicos a buscar, ex.: 'prazo para contestação'.",
                },
                "norma": _anulavel(
                    _TEXTO,
                    "Restringe a busca a uma norma: apelido (CPC, CLT, Código Civil, "
                    "Lei 8.078/1990) ou URN; null para buscar em todas.",
                ),
            }
        ),
        "strict": True,
    },
    {
        "name": "buscar_jurisprudencia",
        "description": (
            "Busca súmulas e teses dos tribunais superiores no acervo (até 8). Cada resultado traz "
            "o id [T<n>] para citação."
        ),
        "input_schema": _entrada(
            {
                "consulta": {
                    "type": "string",
                    "description": "Tema a buscar, ex.: 'estabilidade da gestante'.",
                },
                "tribunal": _anulavel(
                    {"type": "string", "enum": TRIBUNAIS},
                    "Restringe a um tribunal; null para todos.",
                ),
            }
        ),
        "strict": True,
    },
    {
        "name": "ler_artigo",
        "description": ("Lê o texto integral de um artigo, com vigência e id [T<n>] para citação."),
        "input_schema": _entrada(
            {
                "norma": {
                    "type": "string",
                    "description": "Apelido (CPC, CF, ADCT, CLT...) ou URN da norma.",
                },
                "artigo": {"type": "string", "description": "Número do artigo, ex.: '335'."},
            }
        ),
        "strict": True,
    },
]


class AcervoConsultavel(Protocol):
    """Parte do `Acervo` usada pelas ferramentas."""

    @property
    def apelidos(self) -> Mapping[str, RefNorma]: ...

    def existe_norma(self, urn: str) -> bool: ...

    def urn_por_numero(self, ref: RefLei) -> str | None: ...

    def buscar(
        self,
        consulta: str,
        *,
        tipo_fonte: TipoFonte | None = None,
        tribunal: str | None = None,
        norma_urn: str | None = None,
    ) -> list[TrechoRecuperado]: ...

    def ler_artigo(self, norma: str, artigo: str) -> TrechoRecuperado | None: ...


class _EntradaInvalida(Exception):
    pass


def _texto_obrigatorio(entrada: dict, campo: str) -> str:
    valor = entrada.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise _EntradaInvalida(f"'{campo}' deve ser um texto não vazio.")
    return valor.strip()


def _texto_opcional(entrada: dict, campo: str) -> str | None:
    valor = entrada.get(campo)
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise _EntradaInvalida(f"'{campo}' deve ser um texto ou null.")
    return valor.strip() or None


def resolver_norma(acervo: AcervoConsultavel, norma: str) -> str | None:
    """URN existente no acervo para `norma`, ou None.

    Ordem: tabela de apelidos; URN explícita (`urn:`/`jur:`); citação no texto
    ("Lei nº 13.105/2015", "Lei 8078/90", "o CPC") via extrator.
    """
    texto = norma.strip()
    ref = acervo.apelidos.get(normalizar_nome(texto))
    if ref is not None:
        urn: str | None = ref.urn
    elif texto.lower().startswith(("urn:", "jur:")):
        urn = texto
    else:
        urn = None
        for citacao in extrair_citacoes(texto, acervo.apelidos):
            if isinstance(citacao.norma, RefLei):
                urn = acervo.urn_por_numero(citacao.norma)
            elif citacao.norma is not None:
                urn = citacao.norma.urn
            if urn is not None:
                break
    return urn if urn is not None and acervo.existe_norma(urn) else None


def _formatar(trecho: TrechoRecuperado, max_chars: int | None) -> str:
    vigencia = "REVOGADO" if trecho.revogado else "vigente"
    texto = trecho.texto if max_chars is None else trecho.texto[:max_chars]
    return f"[T{trecho.id}] {trecho.caminho} ({vigencia})\n{texto}"


class ExecutorFerramentas:
    def __init__(self, acervo: AcervoConsultavel) -> None:
        self._acervo = acervo

    def executar(self, chamada: ChamadaFerramenta) -> tuple[str, list[TrechoRecuperado], bool]:
        """Executa a chamada; devolve (texto do tool_result, trechos, is_error)."""
        try:
            trechos, max_chars = self._despachar(chamada.nome, chamada.entrada)
        except _EntradaInvalida as e:
            return f"Erro: {e}", [], True
        if not trechos:
            return NENHUM_RESULTADO, [], False
        return "\n\n".join(_formatar(t, max_chars) for t in trechos), trechos, False

    def _despachar(self, nome: str, entrada: dict) -> tuple[list[TrechoRecuperado], int | None]:
        if nome == "buscar_legislacao":
            consulta = _texto_obrigatorio(entrada, "consulta")
            norma = _texto_opcional(entrada, "norma")
            urn = self._urn(norma) if norma is not None else None
            achados = self._acervo.buscar(consulta, tipo_fonte="legislacao", norma_urn=urn)
            return achados, _MAX_CHARS_BUSCA
        if nome == "buscar_jurisprudencia":
            consulta = _texto_obrigatorio(entrada, "consulta")
            tribunal = _texto_opcional(entrada, "tribunal")
            if tribunal is not None and tribunal not in TRIBUNAIS:
                raise _EntradaInvalida(f"'tribunal' deve ser um de {', '.join(TRIBUNAIS)} ou null.")
            achados = self._acervo.buscar(consulta, tipo_fonte="jurisprudencia", tribunal=tribunal)
            return achados, _MAX_CHARS_BUSCA
        if nome == "ler_artigo":
            norma = _texto_obrigatorio(entrada, "norma")
            artigo = _texto_obrigatorio(entrada, "artigo")
            urn = self._urn(norma)
            # apelido segue para o acervo como veio: preserva o segmento (ex.: ADCT)
            apelido = normalizar_nome(norma) in self._acervo.apelidos
            achado = self._acervo.ler_artigo(norma if apelido else urn, artigo)
            # leitura de um artigo devolve o texto integral (spec §7)
            return ([achado] if achado is not None else []), None
        raise _EntradaInvalida(f"ferramenta desconhecida: {nome}.")

    def _urn(self, norma: str) -> str:
        urn = resolver_norma(self._acervo, norma)
        if urn is None:
            raise _EntradaInvalida(
                f"Norma não reconhecida: '{norma}'. Use um apelido (CPC, CLT, CF…), "
                "'Lei 8.078/1990', uma URN, ou null para buscar em todo o acervo."
            )
        return urn
