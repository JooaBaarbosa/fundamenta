import { PaginaLegal } from './PaginaLegal'

export function Termos() {
  return (
    <PaginaLegal titulo="Termos de uso" atualizacao="24 de outubro de 2026">
      <p>
        O Fundamenta é um assistente de pesquisa jurídica para advogados, executado localmente. Ao
        usá-lo, você concorda com os pontos abaixo.
      </p>

      <h2>Natureza do conteúdo</h2>
      <ul>
        <li>
          As respostas e análises são geradas por IA e têm caráter apenas informativo. Este app não
          é aconselhamento jurídico e não substitui a análise de um profissional habilitado.
        </li>
        <li>
          Cada citação passa por um verificador automático, que confere se a norma ou o trecho
          existe no acervo e se está em vigor. Ele não confere se o trecho sustenta a afirmação
          feita; essa leitura é sua.
        </li>
        <li>
          O acervo é uma conversão automática dos textos oficiais e pode conter erros. Confira
          sempre a fonte oficial e o Diário Oficial antes de usar qualquer conteúdo.
        </li>
      </ul>

      <h2>Acervo e créditos</h2>
      <p>
        A legislação e a jurisprudência vêm do repositório{' '}
        <a
          href="https://github.com/ctresb/leis"
          target="_blank"
          rel="noopener noreferrer"
          className="text-primary underline underline-offset-2"
        >
          ctresb/leis
        </a>
        , sob licença MIT, Copyright (c) 2026 João Davi. A cobertura atual se limita à legislação
        federal e à jurisprudência dos tribunais superiores incluídas na primeira carga.
      </p>

      <h2>Custos e uso</h2>
      <p>
        Cada mensagem enviada consome a API paga da Anthropic com a chave configurada por quem
        instalou o app. Há tetos de gasto por usuário e global, e o uso aparece na interface.
        Não cole dados pessoais reais de clientes ou partes.
      </p>

      <h2>Sem garantia</h2>
      <p>
        O software é fornecido como está, sem garantia de qualquer tipo, inclusive de exatidão,
        completude ou adequação a um caso específico. Quem o usa assume a responsabilidade pelas
        decisões tomadas a partir dele.
      </p>
    </PaginaLegal>
  )
}
