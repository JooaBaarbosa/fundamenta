import { FlaskConicalIcon } from 'lucide-react'

/** Marca dados de demonstração, para não serem lidos como caso ou resultado real. */
export function SeloDemo() {
  return (
    <span
      title="Caso fictício de demonstração, com análise pré-gravada"
      className="inline-flex shrink-0 items-center gap-1 rounded-md bg-amber-50 px-1.5 py-px text-[0.68rem] leading-5 font-medium text-amber-900 ring-1 ring-amber-600/30 ring-inset"
    >
      <FlaskConicalIcon aria-hidden="true" className="size-3" />
      Demonstração
    </span>
  )
}
