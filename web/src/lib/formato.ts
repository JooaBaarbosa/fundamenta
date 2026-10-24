/** Valor em dólar no formato brasileiro; valores abaixo de 1 centavo ganham 4 casas. */
export function formatarUsd(valor: string | number): string {
  const n = Number(valor)
  if (!Number.isFinite(n)) return 'n/d'
  const casas = n > 0 && n < 0.01 ? 4 : 2
  return n.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas })
}

export function formatarMilhar(n: number): string {
  return n.toLocaleString('pt-BR')
}

const NOMES_MODELO: Record<string, string> = {
  'claude-haiku-5-5': 'Haiku 5.5',
  'claude-sonnet-5-5': 'Sonnet 5.5',
}

export function nomeModelo(modelo: string | null): string | null {
  return modelo === null ? null : (NOMES_MODELO[modelo] ?? modelo)
}
