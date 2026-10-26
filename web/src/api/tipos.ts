// Tipos espelhando os esquemas do backend (api/esquemas.py, retrieval/tipos.py,
// citations/verificador.py, budget/medidor.py, agent/prompts.py).
// Datas chegam como string ISO; Decimal chega como string.

export interface Usuario {
  id: number
  email: string
}

export interface Caso {
  id: number
  titulo: string
  arquivado: boolean
  criado_em: string
  atualizado_em: string
}

export type Selo = 'verificada' | 'revogada' | 'fora_do_acervo' | 'nao_fundamentada'

export type OrigemCitacao = 'id' | 'texto'

export interface CitacaoVerificada {
  rotulo: string
  selo: Selo
  trecho_id: number | null
  origem: OrigemCitacao
}

export type TipoFonte = 'legislacao' | 'jurisprudencia'

export interface TrechoRecuperado {
  id: number
  norma_urn: string
  titulo_norma: string
  rotulo: string
  rotulo_chave: string
  caminho: string
  texto: string
  revogado: boolean
  fonte_url: string
  tipo_fonte: TipoFonte
  tribunal: string | null
}

/** Resposta do endpoint do acervo: o trecho acompanhado do aviso fixo. */
export interface TrechoComAviso extends TrechoRecuperado {
  aviso: string
}

export interface Vizinhos {
  anterior: TrechoRecuperado | null
  proximo: TrechoRecuperado | null
}

export type ModoMensagem = 'pergunta' | 'caso'

export interface Mensagem {
  id: number
  papel: string
  modo: ModoMensagem
  /** Pergunta: {texto}; resposta: {texto} ou a Analise, conforme o modo. */
  conteudo: Record<string, unknown>
  citacoes: CitacaoVerificada[] | null
  modelo: string | null
  /** Decimal serializado como string, ex.: "0.001234". */
  custo_usd: string
  status: string
  criado_em: string
}

export interface ResumoUso {
  usado_usuario: string
  teto_usuario: string
  usado_global: string
  teto_global: string
}

export interface ItemCitado {
  citacoes: string[]
}

export interface QuestaoJuridica {
  questao: string
  fundamentos: (ItemCitado & { afirmacao: string })[]
  jurisprudencia: (ItemCitado & { tese: string })[]
}

/** Análise estruturada do modo caso (ESQUEMA_ANALISE). */
export interface Analise {
  fatos_relevantes: string[]
  questoes_juridicas: QuestaoJuridica[]
  teses_possiveis: string[]
  riscos_e_contrapontos: (ItemCitado & { texto: string })[]
  informacoes_faltantes: string[]
  proximos_passos: string[]
}

export interface Credenciais {
  email: string
  senha: string
}
