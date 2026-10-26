import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ErroApi } from '@/api/cliente'

import { enviarMensagem, lerEventosSSE, type EventoMensagem } from './sse'

function streamDe(pedacos: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  const codificador = new TextEncoder()
  return new ReadableStream({
    start(controle) {
      for (const p of pedacos) controle.enqueue(typeof p === 'string' ? codificador.encode(p) : p)
      controle.close()
    },
  })
}

function respostaSSE(pedacos: (string | Uint8Array)[]): Response {
  return new Response(streamDe(pedacos), {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
  })
}

async function coletar(resposta: Response) {
  const eventos: { evento: string; dados: unknown }[] = []
  for await (const e of lerEventosSSE(resposta)) eventos.push(e)
  return eventos
}

describe('lerEventosSSE', () => {
  it('junta um evento partido entre chunks e lê vários eventos por chunk', async () => {
    const eventos = await coletar(
      respostaSSE(['event: delta\ndata: {"texto":"Ol', 'á"}\n\nevent: done\ndata: {}\n\n']),
    )

    expect(eventos).toHaveLength(2)
    expect(eventos[0]).toEqual({ evento: 'delta', dados: { texto: 'Olá' } })
    expect((eventos[0].dados as { texto: string }).texto).toBe('Olá')
    expect(eventos[1]).toEqual({ evento: 'done', dados: {} })
  })

  it('ignora keepalive, tolera CRLF e caractere multibyte partido entre chunks', async () => {
    const bytes = new TextEncoder().encode('event: status\r\ndata: {"texto":"ação"}\r\n\r\n')
    const meio = bytes.indexOf(0xc3) + 1 // corta no meio do "ç"

    const eventos = await coletar(
      respostaSSE([': ping\n\n', bytes.slice(0, meio), bytes.slice(meio)]),
    )

    expect(eventos).toEqual([{ evento: 'status', dados: { texto: 'ação' } }])
  })

  it('descarta um evento incompleto no fim do stream', async () => {
    const eventos = await coletar(respostaSSE(['event: delta\ndata: {"texto":"a"}\n\nevent: de']))

    expect(eventos).toEqual([{ evento: 'delta', dados: { texto: 'a' } }])
  })
})

describe('enviarMensagem', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('envia o corpo e repassa cada evento', async () => {
    fetchMock.mockResolvedValue(
      respostaSSE(['event: status\ndata: {"texto":"buscando: gestante"}\n\n', ': ping\n\n']),
    )
    const recebidos: EventoMensagem[] = []

    await enviarMensagem(7, { texto: 'Oi', modo: 'pergunta', aprofundado: false }, (e) =>
      recebidos.push(e),
    )

    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/casos/7/mensagens')
    expect(init?.method).toBe('POST')
    expect(init?.credentials).toBe('include')
    expect(JSON.parse(init?.body as string)).toEqual({
      texto: 'Oi',
      modo: 'pergunta',
      aprofundado: false,
    })
    expect(recebidos).toEqual([{ evento: 'status', dados: { texto: 'buscando: gestante' } }])
  })

  it.each([409, 422, 503])('trata a resposta %i não-SSE como ErroApi com o detail', async (status) => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Aguarde a resposta anterior terminar.' }), {
        status,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    const promessa = enviarMensagem(1, { texto: 'x', modo: 'caso', aprofundado: true }, () => {})

    await expect(promessa).rejects.toBeInstanceOf(ErroApi)
    await expect(promessa).rejects.toMatchObject({
      status,
      mensagem: 'Aguarde a resposta anterior terminar.',
    })
  })

  it('falha de rede vira ErroApi com status 0', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))

    await expect(
      enviarMensagem(1, { texto: 'x', modo: 'caso', aprofundado: false }, () => {}),
    ).rejects.toMatchObject({ status: 0, mensagem: 'Não foi possível conectar ao servidor.' })
  })
})
