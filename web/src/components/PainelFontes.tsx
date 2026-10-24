import {
  ArrowLeftIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ExternalLinkIcon,
  LibraryIcon,
} from 'lucide-react'

import { useTrecho, useVizinhos } from '@/api/mesa'
import type { TrechoRecuperado } from '@/api/tipos'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

interface Props {
  /** Ids dos trechos recuperados no caso, na ordem em que apareceram. */
  ids: number[]
  /** Trechos já conhecidos (eventos `fonte`); os demais são buscados no acervo. */
  conhecidos: Map<number, TrechoRecuperado>
  /** Trecho aberto em detalhe (`null` mostra a lista). */
  aberto: number | null
  aoAbrir: (id: number | null) => void
}

function SeloVigencia({ revogado }: { revogado: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center rounded-md px-1.5 py-px text-[0.72rem] leading-5 font-medium ring-1 ring-inset',
        revogado
          ? 'bg-amber-50 text-amber-900 ring-amber-600/30'
          : 'bg-emerald-50 text-emerald-800 ring-emerald-600/25',
      )}
    >
      {revogado ? 'revogado' : 'vigente'}
    </span>
  )
}

function LinkOficial({ url }: { url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 rounded-sm text-xs font-medium text-primary underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      fonte oficial
      <ExternalLinkIcon aria-hidden="true" className="size-3" />
    </a>
  )
}

function titulo(t: TrechoRecuperado): string {
  return `${t.titulo_norma}, ${t.rotulo}`
}

function CartaoFonte({
  id,
  conhecido,
  aoAbrir,
}: {
  id: number
  conhecido: TrechoRecuperado | undefined
  aoAbrir: (id: number) => void
}) {
  const consulta = useTrecho(conhecido ? null : id)
  const t = conhecido ?? consulta.data
  if (!t) {
    return (
      <li className="rounded-lg border bg-card px-3 py-2.5 text-xs text-muted-foreground">
        {consulta.isError ? consulta.error.mensagem : 'Carregando trecho…'}
      </li>
    )
  }
  return (
    <li className="group rounded-lg border bg-card shadow-xs transition-colors hover:border-primary/40">
      <button
        type="button"
        onClick={() => aoAbrir(t.id)}
        className="flex w-full flex-col gap-1 rounded-t-lg px-3 pt-2.5 pb-1.5 text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <span className="flex items-start justify-between gap-2">
          <span className="text-sm leading-snug font-semibold text-primary">{titulo(t)}</span>
          <SeloVigencia revogado={t.revogado} />
        </span>
        {t.tribunal && <span className="text-[0.7rem] text-muted-foreground">{t.tribunal}</span>}
        <span className="line-clamp-3 text-xs leading-relaxed text-foreground/75">{t.texto}</span>
      </button>
      <div className="px-3 pb-2">
        <LinkOficial url={t.fonte_url} />
      </div>
    </li>
  )
}

function DetalheTrecho({ id, aoAbrir }: { id: number; aoAbrir: (id: number | null) => void }) {
  const trecho = useTrecho(id)
  const vizinhos = useVizinhos(id)
  const anterior = vizinhos.data?.anterior ?? null
  const proximo = vizinhos.data?.proximo ?? null

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <Button variant="ghost" size="sm" onClick={() => aoAbrir(null)}>
          <ArrowLeftIcon aria-hidden="true" />
          Todas as fontes
        </Button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        {trecho.isPending && <p className="text-sm text-muted-foreground">Carregando trecho…</p>}
        {trecho.isError && (
          <p role="alert" className="text-sm text-destructive">
            {trecho.error.mensagem}
          </p>
        )}
        {trecho.data && (
          <article className="flex flex-col gap-3">
            <header className="flex flex-col gap-1.5">
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-serif text-lg leading-snug font-semibold text-primary">
                  {titulo(trecho.data)}
                </h3>
                <SeloVigencia revogado={trecho.data.revogado} />
              </div>
              {trecho.data.caminho && (
                <p className="text-xs leading-relaxed text-muted-foreground">{trecho.data.caminho}</p>
              )}
              {trecho.data.tribunal && (
                <p className="text-xs text-muted-foreground">{trecho.data.tribunal}</p>
              )}
            </header>
            <p className="font-serif text-[0.95rem] leading-relaxed whitespace-pre-line text-foreground/90">
              {trecho.data.texto}
            </p>
            <LinkOficial url={trecho.data.fonte_url} />
          </article>
        )}
      </div>
      <nav aria-label="Navegar entre trechos" className="grid grid-cols-2 gap-2 border-t px-4 py-3">
        <Button
          variant="outline"
          className="h-auto justify-start py-1.5"
          disabled={!anterior}
          aria-label={anterior ? `Anterior: ${anterior.rotulo}` : 'Anterior'}
          onClick={() => anterior && aoAbrir(anterior.id)}
        >
          <ChevronLeftIcon aria-hidden="true" />
          <span className="flex min-w-0 flex-col items-start">
            <span>Anterior</span>
            {anterior && (
              <span className="max-w-full truncate text-[0.7rem] font-normal text-muted-foreground">
                {anterior.rotulo}
              </span>
            )}
          </span>
        </Button>
        <Button
          variant="outline"
          className="h-auto justify-end py-1.5"
          disabled={!proximo}
          aria-label={proximo ? `Próximo: ${proximo.rotulo}` : 'Próximo'}
          onClick={() => proximo && aoAbrir(proximo.id)}
        >
          <span className="flex min-w-0 flex-col items-end">
            <span>Próximo</span>
            {proximo && (
              <span className="max-w-full truncate text-[0.7rem] font-normal text-muted-foreground">
                {proximo.rotulo}
              </span>
            )}
          </span>
          <ChevronRightIcon aria-hidden="true" />
        </Button>
      </nav>
    </div>
  )
}

export function PainelFontes({ ids, conhecidos, aberto, aoAbrir }: Props) {
  if (aberto !== null) return <DetalheTrecho key={aberto} id={aberto} aoAbrir={aoAbrir} />
  return (
    <div className="flex h-full min-h-0 flex-col">
      <h2 className="border-b px-4 py-3 text-sm font-semibold text-primary">Fontes ({ids.length})</h2>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        {ids.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-10 text-center text-sm text-muted-foreground">
            <LibraryIcon aria-hidden="true" className="size-6 text-muted-foreground/60" />
            <p>Os trechos de lei e de jurisprudência consultados aparecem aqui.</p>
          </div>
        ) : (
          <ul className="flex flex-col gap-2.5">
            {ids.map((id) => (
              <CartaoFonte key={id} id={id} conhecido={conhecidos.get(id)} aoAbrir={aoAbrir} />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
