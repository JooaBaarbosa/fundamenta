import { PaginaLegal } from './PaginaLegal'

export function Privacidade() {
  return (
    <PaginaLegal titulo="Política de privacidade" atualizacao="24 de outubro de 2026">
      <p>
        O Fundamenta é um aplicativo que roda localmente, na máquina de quem o instala (via Docker
        Compose). Não existe versão hospedada, e quem executa o app é o responsável pelos dados
        guardados nele.
      </p>

      <h2>Quais dados são guardados e onde</h2>
      <ul>
        <li>E-mail e senha da conta; a senha é guardada apenas como hash (Argon2), nunca em texto.</li>
        <li>
          Os casos, as mensagens enviadas, as respostas geradas e o registro de uso e custo de cada
          chamada ao modelo.
        </li>
        <li>
          Tudo fica no banco Postgres local do próprio app, num volume do Docker nesta máquina. Nada
          é enviado a servidores do projeto, porque eles não existem.
        </li>
      </ul>

      <h2>O que sai da máquina</h2>
      <p>
        Quando você envia uma mensagem, o texto dela, o histórico daquele caso e os trechos do
        acervo consultados são enviados à API da Anthropic para gerar a resposta. Esse envio segue
        as políticas da Anthropic. Por isso, não cole dados pessoais reais de clientes ou partes:
        use relatos anonimizados (LGPD).
      </p>
      <p>
        Navegar pelo caso de demonstração e pelo acervo não envia nada à Anthropic. Sem a chave da
        API configurada, nenhuma mensagem é enviada.
      </p>

      <h2>Cookies e rastreamento</h2>
      <p>
        O app usa um único cookie, de sessão, para manter você conectado. Não há cookies de
        terceiros, analytics, pixels ou qualquer outro rastreamento.
      </p>

      <h2>Exclusão</h2>
      <p>
        Excluir um caso apaga fisicamente do banco o caso e todas as suas mensagens. O registro de
        custo das chamadas já feitas é mantido sem ligação com o caso, para o controle de gasto.
        Para apagar tudo, quem administra a instalação pode remover o volume do banco com{' '}
        <code>docker compose down -v</code>.
      </p>
    </PaginaLegal>
  )
}
