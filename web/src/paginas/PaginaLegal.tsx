import { ArrowLeftIcon, ScaleIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { Rodape } from '@/components/Rodape'

/** Moldura das páginas públicas de privacidade e termos. */
export function PaginaLegal({
  titulo,
  atualizacao,
  children,
}: {
  titulo: string
  atualizacao: string
  children: ReactNode
}) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="flex h-12 shrink-0 items-center gap-2 bg-primary px-4 font-serif text-lg font-semibold text-primary-foreground">
        <ScaleIcon aria-hidden="true" className="size-5 opacity-90" />
        Fundamenta
      </header>
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-8">
        <Link
          to="/"
          className="mb-6 inline-flex items-center gap-1.5 text-sm text-primary underline-offset-2 hover:underline"
        >
          <ArrowLeftIcon aria-hidden="true" className="size-4" />
          Voltar ao Fundamenta
        </Link>
        <article className="flex flex-col gap-4 text-[0.95rem] leading-relaxed text-foreground/90 [&_h2]:mt-4 [&_h2]:font-serif [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-primary [&_ul]:list-disc [&_ul]:pl-5">
          <h1 className="font-serif text-2xl font-semibold text-primary">{titulo}</h1>
          <p className="text-sm text-muted-foreground">Última atualização: {atualizacao}</p>
          {children}
        </article>
      </main>
      <Rodape />
    </div>
  )
}
