import { Link } from 'react-router-dom'

import { cn } from '@/lib/utils'

import { AvisoFixo } from './AvisoFixo'

const LINK =
  'rounded-sm underline-offset-2 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

/** Rodapé com os links de privacidade e termos; na mesa de trabalho, junto do aviso fixo. */
export function Rodape({ comAviso = false, className }: { comAviso?: boolean; className?: string }) {
  return (
    <footer className={cn('shrink-0 border-t', className)}>
      {comAviso && <AvisoFixo />}
      <nav
        aria-label="Informações legais"
        className="flex items-center justify-center gap-4 px-4 py-1.5 text-[0.7rem] text-muted-foreground"
      >
        <Link to="/privacidade" className={LINK}>
          Política de privacidade
        </Link>
        <Link to="/termos" className={LINK}>
          Termos de uso
        </Link>
      </nav>
    </footer>
  )
}
