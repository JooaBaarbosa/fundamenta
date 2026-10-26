import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Caso, Mensagem } from '@/api/tipos'

import { Conversa } from './Conversa'

const caso: Caso = {
  id: 1,
  titulo: 'Gestante em contrato de experiência',
  arquivado: false,
  criado_em: '2026-10-22T10:00:00Z',
  atualizado_em: '2026-10-22T10:00:00Z',
}

function json(status: number, corpo: unknown): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function evento(nome: string, dados: unknown): string {
  return `event: ${nome}\ndata: ${JSON.stringify(dados)}\n\n`
}

/** Stream SSE controlado pelo teste: `enviar` empurra texto, `fechar` encerra. */
function streamControlado() {
  let controle!: ReadableStreamDefaultController<Uint8Array>
  const stream = new ReadableStream<Uint8Array>({ start: (c) => void (controle = c) })
  const codificador = new TextEncoder()
  return {
    resposta: new Response(stream, { headers: { 'Content-Type': 'text/event-stream' } }),
    enviar: (texto: string) => controle.enqueue(codificador.encode(texto)),
    fechar: () => controle.close(),
  }
}

function renderizar(props: Partial<Parameters<typeof Conversa>[0]> = {}) {
  const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={cliente}>
      <Conversa caso={caso} aoAbrirFonte={() => {}} aoReceberFonte={() => {}} {...props} />
    </QueryClientProvider>,
  )
}

async function escreverEEnviar(texto: string) {
  const usuario = userEvent.setup()
  await usuario.type(await screen.findByLabelText('Mensagem'), texto)
  await usuario.click(screen.getByRole('button', { name: 'Enviar' }))
}

describe('Conversa', () => {
  const fetchMock = vi.fn<typeof fetch>()
  let historico: Mensagem[] = []
  let respostaPost: () => Promise<Response> = async () => json(500, {})

  beforeEach(() => {
    historico = []
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockImplementation(async (url, init) => {
      if (init?.method === 'POST') return respostaPost()
      if (String(url) === '/api/casos/1/mensagens') return json(200, historico)
      return json(404, { detail: 'não mockado' })
    })
  })

  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('status → delta → done: mostra a linha de status, o texto e depois o custo', async () => {
    const s = streamControlado()
    respostaPost = async () => s.resposta
    renderizar()

    await escreverEEnviar('Gestante tem estabilidade?')

    s.enviar(evento('status', { texto: 'buscando: estabilidade gestante' }))
    s.enviar(evento('delta', { texto: 'Sim, a gestante tem ' }))
    s.enviar(evento('delta', { texto: 'estabilidade.' }))
    expect(await screen.findByText('buscando: estabilidade gestante')).toBeInTheDocument()
    expect(await screen.findByText('Sim, a gestante tem estabilidade.')).toBeInTheDocument()
    expect(screen.queryByText(/US\$ 0,0012/)).not.toBeInTheDocument()

    s.enviar(
      evento('done', {
        mensagem_id: 9,
        tokens_entrada: 1200,
        tokens_saida: 300,
        custo_usd: '0.001234',
      }),
    )
    s.fechar()
    expect(await screen.findByText(/US\$ 0,0012/)).toBeInTheDocument()
    expect(screen.getByText('Gestante tem estabilidade?')).toBeInTheDocument()
  })

  it('evento erro de orçamento mostra a mensagem do servidor', async () => {
    const s = streamControlado()
    respostaPost = async () => s.resposta
    renderizar()

    await escreverEEnviar('Outra pergunta')
    s.enviar(
      evento('erro', {
        codigo: 'orcamento',
        mensagem: 'Limite de gasto atingido (US$ 0,50 de US$ 0,50).',
      }),
    )
    s.enviar(
      evento('done', { mensagem_id: 3, tokens_entrada: 0, tokens_saida: 0, custo_usd: '0' }),
    )
    s.fechar()

    expect(
      await screen.findByText('Limite de gasto atingido (US$ 0,50 de US$ 0,50).'),
    ).toBeInTheDocument()
  })

  it('resposta 409 não-SSE mostra o detail na conversa', async () => {
    respostaPost = async () => json(409, { detail: 'Aguarde a resposta anterior terminar.' })
    renderizar()

    await escreverEEnviar('Pergunta')

    expect(await screen.findByText('Aguarde a resposta anterior terminar.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Enviar' })).toBeEnabled()
  })

  it('falha de rede mostra a mensagem na conversa', async () => {
    respostaPost = async () => {
      throw new TypeError('Failed to fetch')
    }
    renderizar()

    await escreverEEnviar('Pergunta')

    expect(await screen.findByText('Não foi possível conectar ao servidor.')).toBeInTheDocument()
  })

  it('envia no modo "Analisar caso" com aprofundado e repassa as fontes recebidas', async () => {
    const s = streamControlado()
    respostaPost = async () => s.resposta
    const aoReceberFonte = vi.fn()
    renderizar({ aoReceberFonte })
    const usuario = userEvent.setup()

    await usuario.click(await screen.findByRole('button', { name: 'Analisar caso' }))
    await usuario.click(screen.getByRole('checkbox', { name: 'Modo aprofundado' }))
    await escreverEEnviar('Cliente dispensada no 80º dia…')
    const trecho = {
      id: 5,
      norma_urn: 'urn:lex:br:federal:decreto.lei:1943;5452',
      titulo_norma: 'CLT',
      rotulo: 'Art. 391-A',
      rotulo_chave: 'art391-a',
      caminho: 'Título III › Capítulo III',
      texto: 'A confirmação do estado de gravidez…',
      revogado: false,
      fonte_url: 'https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm',
      tipo_fonte: 'legislacao',
      tribunal: null,
    }
    s.enviar(evento('fonte', trecho))
    s.enviar(evento('done', { mensagem_id: 2, tokens_entrada: 1, tokens_saida: 1, custo_usd: '0' }))
    s.fechar()

    await screen.findByText(/US\$ 0,00/)
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(post[1]?.body as string)).toEqual({
      texto: 'Cliente dispensada no 80º dia…',
      modo: 'caso',
      aprofundado: true,
    })
    expect(aoReceberFonte).toHaveBeenCalledWith(trecho)
  })

  it('Ctrl+Enter duas vezes seguidas envia uma única mensagem', async () => {
    const s = streamControlado()
    respostaPost = async () => s.resposta
    renderizar()
    const usuario = userEvent.setup()

    const campo = await screen.findByLabelText('Mensagem')
    await usuario.type(campo, 'Pergunta')
    // as duas teclas chegam antes de o React renderizar de novo (estado ainda "livre")
    act(() => {
      fireEvent.keyDown(campo, { key: 'Enter', ctrlKey: true })
      fireEvent.keyDown(campo, { key: 'Enter', ctrlKey: true })
    })
    s.enviar(evento('done', { mensagem_id: 2, tokens_entrada: 1, tokens_saida: 1, custo_usd: '0' }))
    s.fechar()

    await screen.findByText(/US\$ 0,00/)
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(1)
  })

  it('resposta interrompida sem done ainda atualiza mensagens e uso', async () => {
    const s = streamControlado()
    respostaPost = async () => s.resposta
    renderizar()
    const getsDe = (url: string) =>
      fetchMock.mock.calls.filter(([u, init]) => String(u) === url && !init?.method).length

    await escreverEEnviar('Pergunta')
    const antes = getsDe('/api/casos/1/mensagens')
    s.enviar(evento('delta', { texto: 'Começo da resposta' }))
    s.fechar()

    expect(
      await screen.findByText('A resposta foi interrompida antes de terminar. Tente novamente.'),
    ).toBeInTheDocument()
    await vi.waitFor(() => expect(getsDe('/api/casos/1/mensagens')).toBeGreaterThan(antes))
  })

  it('mostra o selo "Demonstração" no caso demo', async () => {
    renderizar({ caso: { ...caso, titulo: 'Demonstração: gestante em contrato de experiência' } })

    const selo = await screen.findByText('Demonstração')
    expect(selo).not.toHaveClass('rounded-full')
  })

  it('reabre o histórico com a análise gravada e os selos', async () => {
    historico = [
      {
        id: 1,
        papel: 'usuario',
        modo: 'caso',
        conteudo: { texto: 'Cliente dispensada no 80º dia…' },
        citacoes: null,
        modelo: null,
        custo_usd: '0',
        status: 'ok',
        criado_em: '2026-10-22T10:00:00Z',
      },
      {
        id: 2,
        papel: 'assistente',
        modo: 'caso',
        conteudo: {
          analise: {
            fatos_relevantes: ['Dispensa no 80º dia.'],
            questoes_juridicas: [
              {
                questao: 'Há estabilidade?',
                fundamentos: [{ afirmacao: 'Sim.', citacoes: ['T5'] }],
                jurisprudencia: [],
              },
            ],
            teses_possiveis: [],
            riscos_e_contrapontos: [],
            informacoes_faltantes: [],
            proximos_passos: [],
          },
          markdown: '## Fatos relevantes',
          fontes: [5],
        },
        citacoes: [{ rotulo: 'CLT, Art. 391-A', selo: 'verificada', trecho_id: 5, origem: 'id' }],
        modelo: 'claude-haiku-5-5',
        custo_usd: '0.004100',
        status: 'ok',
        criado_em: '2026-10-22T10:00:05Z',
      },
    ]
    const aoAbrirFonte = vi.fn()
    renderizar({ aoAbrirFonte })

    const selo = await screen.findByRole('button', { name: 'Citação verificada: CLT, Art. 391-A' })
    await userEvent.setup().click(selo)
    expect(aoAbrirFonte).toHaveBeenCalledWith(5)
    expect(screen.getByText('Cliente dispensada no 80º dia…')).toBeInTheDocument()
  })
})
