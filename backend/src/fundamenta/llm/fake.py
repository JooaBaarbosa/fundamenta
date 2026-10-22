"""LLM falso e determinístico para testes."""

from collections.abc import Callable

from fundamenta.llm.tipos import RequisicaoLLM, RespostaLLM

TAMANHO_PEDACO = 20


class FakeLLM:
    """Devolve as respostas do roteiro em ordem e registra as requisições."""

    def __init__(self, roteiro: list[RespostaLLM]) -> None:
        self._roteiro = list(roteiro)
        self.requisicoes: list[RequisicaoLLM] = []

    def gerar(self, req: RequisicaoLLM, ao_texto: Callable[[str], None]) -> RespostaLLM:
        self.requisicoes.append(req)
        assert self._roteiro, "roteiro do FakeLLM esgotado"
        resposta = self._roteiro.pop(0)
        for i in range(0, len(resposta.texto), TAMANHO_PEDACO):
            ao_texto(resposta.texto[i : i + TAMANHO_PEDACO])
        return resposta
