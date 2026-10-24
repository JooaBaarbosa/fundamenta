import type { Caso } from '@/api/tipos'

/** Mesmos valores de `fundamenta.seed` (usuário e caso de demonstração). */
export const EMAIL_DEMO = 'demo@fundamenta.local'
export const TITULO_DEMO = 'Demonstração: gestante em contrato de experiência'

/** Caso de demonstração: do usuário demo ou com o título do caso semeado. */
export function ehCasoDemo(caso: Caso, emailUsuario: string | undefined): boolean {
  return emailUsuario === EMAIL_DEMO || caso.titulo === TITULO_DEMO
}
