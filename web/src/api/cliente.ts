interface ErroValidacao {
  msg?: string
}

function textoDoDetalhe(detalhe: unknown, padrao: string): string {
  if (typeof detalhe === 'string') return detalhe
  if (Array.isArray(detalhe)) {
    const msgs = detalhe
      .map((d: ErroValidacao) => (typeof d?.msg === 'string' ? d.msg : null))
      .filter((m): m is string => m !== null)
    if (msgs.length > 0) return msgs.join(' ')
  }
  return padrao
}

export class ErroApi extends Error {
  readonly status: number
  readonly mensagem: string

  constructor(status: number, mensagem: string) {
    super(mensagem)
    this.name = 'ErroApi'
    this.status = status
    this.mensagem = mensagem
  }
}

export const ERRO_CONEXAO = 'Não foi possível conectar ao servidor.'

/** Converte uma resposta HTTP de erro em `ErroApi`, usando o `detail` do servidor. */
export async function erroDaResposta(resposta: Response): Promise<ErroApi> {
  const corpo: unknown = await resposta.json().catch(() => null)
  const detalhe = (corpo as { detail?: unknown } | null)?.detail
  return new ErroApi(resposta.status, textoDoDetalhe(detalhe, 'Não foi possível concluir a operação.'))
}

/** `fetch` em `/api…` com cookie de sessão; falha de rede vira `ErroApi` com status 0. */
export async function buscar(caminho: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  try {
    return await fetch(`/api${caminho}`, { ...init, headers, credentials: 'include' })
  } catch (erro) {
    if (erro instanceof DOMException && erro.name === 'AbortError') throw erro
    throw new ErroApi(0, ERRO_CONEXAO)
  }
}

export async function requisitar<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const resposta = await buscar(caminho, init)
  if (!resposta.ok) throw await erroDaResposta(resposta)
  if (resposta.status === 204) return undefined as T
  return (await resposta.json()) as T
}
