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

export async function requisitar<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  let resposta: Response
  try {
    resposta = await fetch(`/api${caminho}`, { ...init, headers, credentials: 'include' })
  } catch {
    throw new ErroApi(0, 'Não foi possível conectar ao servidor.')
  }
  if (!resposta.ok) {
    const corpo: unknown = await resposta.json().catch(() => null)
    const detalhe = (corpo as { detail?: unknown } | null)?.detail
    throw new ErroApi(
      resposta.status,
      textoDoDetalhe(detalhe, 'Não foi possível concluir a operação.'),
    )
  }
  if (resposta.status === 204) return undefined as T
  return (await resposta.json()) as T
}
