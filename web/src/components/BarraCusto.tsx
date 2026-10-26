import { useUso } from '@/api/mesa'
import { formatarUsd } from '@/lib/formato'
import { cn } from '@/lib/utils'

/** Gasto do usuário frente ao teto (`US$ usado / teto`); atualiza quando a consulta de uso é invalidada. */
export function BarraCusto() {
  const uso = useUso()
  if (!uso.data) {
    return <span className="text-xs text-primary-foreground/70">{uso.isError ? 'Uso indisponível' : 'US$ …'}</span>
  }
  const usado = Number(uso.data.usado_usuario)
  const teto = Number(uso.data.teto_usuario)
  const fracao = teto > 0 ? Math.min(usado / teto, 1) : 0
  const texto = `US$ ${formatarUsd(uso.data.usado_usuario)} / ${formatarUsd(uso.data.teto_usuario)}`
  return (
    <div
      className="flex items-center gap-2"
      title={`Uso global: US$ ${formatarUsd(uso.data.usado_global)} de ${formatarUsd(uso.data.teto_global)}`}
    >
      <span className="text-xs font-medium tabular-nums">{texto}</span>
      <span
        role="meter"
        aria-label="Gasto com o modelo de linguagem"
        aria-valuemin={0}
        aria-valuemax={teto}
        aria-valuenow={usado}
        aria-valuetext={texto}
        className="h-1.5 w-16 overflow-hidden rounded-full bg-primary-foreground/20"
      >
        <span
          className={cn(
            'block h-full rounded-full motion-safe:transition-[width] motion-safe:duration-500',
            fracao >= 0.9 ? 'bg-amber-300' : 'bg-emerald-300',
          )}
          style={{ width: `${Math.max(fracao * 100, usado > 0 ? 3 : 0)}%` }}
        />
      </span>
    </div>
  )
}
