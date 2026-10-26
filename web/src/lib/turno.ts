import type { Analise, CitacaoVerificada, ModoMensagem } from '@/api/tipos'

import type { EventoMensagem } from './sse'

/** Uma troca em andamento (pergunta do usuário + resposta chegando por SSE). */
export interface Turno {
  pergunta: string
  modo: ModoMensagem
  aprofundado: boolean
  status: string[]
  texto: string
  analise: { analise: Analise; markdown: string } | null
  citacoes: CitacaoVerificada[] | null
  erro: string | null
  concluido: { mensagemId: number; custoUsd: string; tokens: number } | null
  emAndamento: boolean
}

export function novoTurno(pergunta: string, modo: ModoMensagem, aprofundado: boolean): Turno {
  return {
    pergunta,
    modo,
    aprofundado,
    status: [],
    texto: '',
    analise: null,
    citacoes: null,
    erro: null,
    concluido: null,
    emAndamento: true,
  }
}

export function aplicarEvento(turno: Turno, e: EventoMensagem): Turno {
  switch (e.evento) {
    case 'status':
      return { ...turno, status: [...turno.status, e.dados.texto] }
    case 'delta':
      return { ...turno, texto: turno.texto + e.dados.texto }
    case 'analise':
      return { ...turno, analise: e.dados }
    case 'citacoes':
      return { ...turno, citacoes: e.dados.citacoes }
    case 'erro':
      return { ...turno, erro: e.dados.mensagem }
    case 'done':
      return {
        ...turno,
        emAndamento: false,
        concluido: {
          mensagemId: e.dados.mensagem_id,
          custoUsd: String(e.dados.custo_usd),
          tokens: (e.dados.tokens_entrada ?? 0) + (e.dados.tokens_saida ?? 0),
        },
      }
    default:
      return turno // `fonte` é tratada por quem mostra o painel; eventos novos são ignorados
  }
}

/** Encerra o turno com erro (falha de rede, resposta não-SSE ou stream cortado). */
export function falharTurno(turno: Turno, mensagem: string): Turno {
  return { ...turno, emAndamento: false, erro: turno.erro ?? mensagem }
}
