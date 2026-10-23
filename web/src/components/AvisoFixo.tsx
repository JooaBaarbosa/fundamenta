import { InfoIcon } from 'lucide-react'

export const TEXTO_AVISO =
  'Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial e o Diário Oficial.'

/** Aviso sempre visível no rodapé da mesa de trabalho. */
export function AvisoFixo() {
  return (
    <footer
      role="note"
      className="flex items-center justify-center gap-2 border-t bg-amber-50/80 px-4 py-1.5 text-center text-xs text-amber-950"
    >
      <InfoIcon aria-hidden="true" className="size-3.5 shrink-0 text-amber-700" />
      <span>{TEXTO_AVISO}</span>
    </footer>
  )
}
