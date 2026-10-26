import { buscar, ErroApi, erroDaResposta } from '@/api/cliente'
import type {
  Analise,
  CitacaoVerificada,
  ModoMensagem,
  TrechoRecuperado,
} from '@/api/tipos'

export interface EventoSSE {
  evento: string
  dados: unknown
}

/** Eventos do POST /api/casos/{id}/mensagens (api/servico_mensagens.py). */
export type EventoMensagem =
  | { evento: 'status'; dados: { texto: string } }
  | { evento: 'fonte'; dados: TrechoRecuperado }
  | { evento: 'delta'; dados: { texto: string } }
  | { evento: 'analise'; dados: { analise: Analise; markdown: string } }
  | { evento: 'citacoes'; dados: { citacoes: CitacaoVerificada[]; resumo: string } }
  | { evento: 'erro'; dados: { codigo: string; mensagem: string } }
  | {
      evento: 'done'
      dados: { mensagem_id: number; tokens_entrada: number; tokens_saida: number; custo_usd: string }
    }

export interface CorpoMensagem {
  texto: string
  modo: ModoMensagem
  aprofundado: boolean
}

export const ERRO_STREAM = 'A conexão caiu durante a resposta. Recarregue o caso para ver o que foi gravado.'

function interpretar(dados: string): unknown {
  try {
    return JSON.parse(dados)
  } catch {
    return dados
  }
}

/**
 * Lê um corpo `text/event-stream` e produz cada evento completo.
 * Tolera eventos partidos entre chunks (inclusive no meio de um caractere UTF-8),
 * vários eventos por chunk, CRLF e comentários (`: ping`). Um evento sem a linha
 * em branco final, no fim do stream, é descartado (como no EventSource).
 */
export async function* lerEventosSSE(resposta: Response): AsyncGenerator<EventoSSE> {
  if (!resposta.body) return
  const leitor = resposta.body.getReader()
  const decodificador = new TextDecoder()
  let buffer = ''
  let evento = ''
  let dados: string[] = []
  try {
    while (true) {
      const { value, done } = await leitor.read()
      if (done) return
      buffer += decodificador.decode(value, { stream: true })
      const linhas = buffer.split(/\r\n|\r|\n/)
      buffer = linhas.pop() ?? '' // a última pode estar incompleta
      for (const linha of linhas) {
        if (linha === '') {
          if (dados.length > 0) yield { evento: evento || 'message', dados: interpretar(dados.join('\n')) }
          evento = ''
          dados = []
          continue
        }
        if (linha.startsWith(':')) continue
        const separador = linha.indexOf(':')
        const campo = separador === -1 ? linha : linha.slice(0, separador)
        let valor = separador === -1 ? '' : linha.slice(separador + 1)
        if (valor.startsWith(' ')) valor = valor.slice(1)
        if (campo === 'event') evento = valor
        else if (campo === 'data') dados.push(valor)
      }
    }
  } finally {
    leitor.releaseLock()
  }
}

/**
 * Envia uma mensagem ao caso e repassa cada evento SSE da resposta.
 * Respostas não-SSE (404/409/422/503) e falhas de rede viram `ErroApi`.
 */
export async function enviarMensagem(
  casoId: number,
  corpo: CorpoMensagem,
  aoEvento: (e: EventoMensagem) => void,
  sinal?: AbortSignal,
): Promise<void> {
  const resposta = await buscar(`/casos/${casoId}/mensagens`, {
    method: 'POST',
    body: JSON.stringify(corpo),
    headers: { Accept: 'text/event-stream' },
    signal: sinal,
  })
  if (!resposta.ok) throw await erroDaResposta(resposta)
  try {
    for await (const e of lerEventosSSE(resposta)) aoEvento(e as EventoMensagem)
  } catch (erro) {
    if (sinal?.aborted || erro instanceof ErroApi) throw erro
    throw new ErroApi(0, ERRO_STREAM)
  }
}
