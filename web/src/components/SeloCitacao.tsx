import { CheckIcon, CircleHelpIcon, TriangleAlertIcon, XIcon, type LucideIcon } from 'lucide-react'

import { cn } from '@/lib/utils'
import type { Selo } from '@/api/tipos'

interface Props {
  /** `null` enquanto o relatório de citações não chegou (selo neutro). */
  selo: Selo | null
  rotulo: string
  onClick?: () => void
}

interface Estilo {
  Icone: LucideIcon | null
  prefixo: string
  descricao: string
  classe: string
}

const ESTILOS: Record<Selo | 'pendente', Estilo> = {
  verificada: {
    Icone: CheckIcon,
    prefixo: '',
    descricao: 'verificada',
    classe: 'bg-emerald-50 text-emerald-800 ring-emerald-600/25 hover:bg-emerald-100',
  },
  revogada: {
    Icone: TriangleAlertIcon,
    prefixo: 'revogada:',
    descricao: 'revogada',
    classe: 'bg-amber-50 text-amber-900 ring-amber-600/30 hover:bg-amber-100',
  },
  fora_do_acervo: {
    Icone: CircleHelpIcon,
    prefixo: 'fora do acervo:',
    descricao: 'fora do acervo',
    classe: 'bg-sky-50 text-sky-900 ring-sky-600/25 hover:bg-sky-100',
  },
  nao_fundamentada: {
    Icone: XIcon,
    prefixo: 'não fundamentada:',
    descricao: 'não fundamentada',
    classe: 'bg-rose-50 text-rose-800 ring-rose-600/25 hover:bg-rose-100',
  },
  pendente: {
    Icone: null,
    prefixo: '',
    descricao: '',
    classe: 'bg-slate-100 text-slate-600 ring-slate-400/30 hover:bg-slate-200',
  },
}

export function SeloCitacao({ selo, rotulo, onClick }: Props) {
  const estilo = ESTILOS[selo ?? 'pendente']
  const aria =
    selo === null ? `Citação ${rotulo}, verificação pendente` : `Citação ${estilo.descricao}: ${rotulo}`
  const classe = cn(
    'mx-1 inline-flex max-w-full items-center gap-1 rounded-md px-1.5 py-px align-baseline text-[0.72rem] leading-5 font-medium whitespace-nowrap ring-1 ring-inset motion-safe:transition-colors',
    estilo.classe,
    selo === null && 'motion-safe:animate-pulse',
  )
  const { Icone } = estilo
  const conteudo = (
    <>
      {Icone && <Icone aria-hidden="true" className="size-3 shrink-0" />}
      {estilo.prefixo && <span aria-hidden="true">{estilo.prefixo}</span>}{' '}
      <span className="truncate">{rotulo}</span>
    </>
  )

  if (!onClick) {
    return (
      <span data-selo={selo ?? 'pendente'} aria-label={aria} className={classe}>
        {conteudo}
      </span>
    )
  }
  return (
    <button
      type="button"
      data-selo={selo ?? 'pendente'}
      aria-label={aria}
      title="Abrir o trecho no painel de fontes"
      onClick={onClick}
      className={cn(
        classe,
        'cursor-pointer focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
      )}
    >
      {conteudo}
    </button>
  )
}
