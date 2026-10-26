import type { CitacaoVerificada, Selo } from '@/api/tipos'

/** Pedaço de texto: trecho literal ou marcador `[T123]`. */
export type Segmento = { tipo: 'texto'; texto: string } | { tipo: 'marcador'; id: number }

const MARCADOR = /\[T(\d+)\]/g

export function segmentar(texto: string): Segmento[] {
  const segmentos: Segmento[] = []
  let inicio = 0
  for (const m of texto.matchAll(MARCADOR)) {
    if (m.index > inicio) segmentos.push({ tipo: 'texto', texto: texto.slice(inicio, m.index) })
    segmentos.push({ tipo: 'marcador', id: Number(m[1]) })
    inicio = m.index + m[0].length
  }
  if (inicio < texto.length) segmentos.push({ tipo: 'texto', texto: texto.slice(inicio) })
  return segmentos
}

/** Id numérico de uma citação da análise (`"T12"`, `"[T12]"` ou `"12"`). */
export function idDaCitacao(citacao: string): number | null {
  const m = /^\s*\[?\s*T?(\d+)\s*\]?\s*$/.exec(citacao)
  return m ? Number(m[1]) : null
}

/** Citação do relatório que corresponde ao trecho `id`, se houver. */
export function citacaoDoTrecho(
  citacoes: CitacaoVerificada[] | null,
  id: number,
): CitacaoVerificada | undefined {
  return (
    citacoes?.find((c) => c.origem === 'id' && c.trecho_id === id) ??
    citacoes?.find((c) => c.trecho_id === id)
  )
}

const NOMES: [Selo, string, string][] = [
  ['verificada', 'verificada', 'verificadas'],
  ['revogada', 'revogada', 'revogadas'],
  ['fora_do_acervo', 'fora do acervo', 'fora do acervo'],
  ['nao_fundamentada', 'não fundamentada', 'não fundamentadas'],
]

/** Mesmo formato de `RelatorioCitacoes.resumo()` no backend: "2 citações · 1 verificada · 1 revogada". */
export function resumoCitacoes(citacoes: CitacaoVerificada[]): string {
  const total = citacoes.length
  const partes = [total === 1 ? '1 citação' : `${total} citações`]
  for (const [selo, singular, plural] of NOMES) {
    const n = citacoes.filter((c) => c.selo === selo).length
    if (n) partes.push(`${n} ${n === 1 ? singular : plural}`)
  }
  return partes.join(' · ')
}
