import { LogOutIcon, ScaleIcon } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { useEu, useLogout } from '@/api/auth'
import { useMensagens } from '@/api/mesa'
import type { Caso, TrechoRecuperado } from '@/api/tipos'
import { AvisoFixo } from '@/components/AvisoFixo'
import { BarraCusto } from '@/components/BarraCusto'
import { Conversa } from '@/components/Conversa'
import { ListaCasos } from '@/components/ListaCasos'
import { PainelFontes } from '@/components/PainelFontes'
import { Button } from '@/components/ui/button'

/** Ids dos trechos usados nas respostas gravadas (`conteudo.fontes`), sem repetição. */
function idsDoHistorico(mensagens: { conteudo: Record<string, unknown> }[] | undefined): number[] {
  const ids = new Set<number>()
  for (const m of mensagens ?? []) {
    const fontes = m.conteudo.fontes
    if (Array.isArray(fontes)) for (const id of fontes) if (typeof id === 'number') ids.add(id)
  }
  return [...ids]
}

export function Mesa() {
  const eu = useEu()
  const logout = useLogout()
  const navegar = useNavigate()
  const [caso, setCaso] = useState<Caso | null>(null)
  const [aberto, setAberto] = useState<number | null>(null)
  const [aoVivo, setAoVivo] = useState<Map<number, TrechoRecuperado>>(() => new Map())
  const casoId = caso?.id ?? null
  const mensagens = useMensagens(casoId)

  // trocou de caso: fecha o trecho aberto e esquece as fontes ao vivo do caso anterior
  const [casoAnterior, setCasoAnterior] = useState<number | null>(null)
  if (casoId !== casoAnterior) {
    setCasoAnterior(casoId)
    setAberto(null)
    setAoVivo(new Map())
  }

  const selecionar = useCallback((novo: Caso | null) => setCaso(novo), [])

  const receberFonte = useCallback((t: TrechoRecuperado) => {
    setAoVivo((m) => (m.has(t.id) ? m : new Map(m).set(t.id, t)))
  }, [])

  const ids = useMemo(() => {
    const todos = new Set(idsDoHistorico(mensagens.data))
    for (const id of aoVivo.keys()) todos.add(id)
    return [...todos]
  }, [mensagens.data, aoVivo])

  function sair() {
    logout.mutate(undefined, {
      onSuccess: () => navegar('/login', { replace: true }),
      onError: (erro) => toast.error(erro.mensagem),
    })
  }

  return (
    <div className="flex h-screen min-h-0 flex-col bg-background">
      <header className="flex h-12 shrink-0 items-center justify-between gap-4 bg-primary px-4 text-primary-foreground">
        <h1 className="flex items-center gap-2 font-serif text-lg font-semibold tracking-tight">
          <ScaleIcon aria-hidden="true" className="size-5 opacity-90" />
          Fundamenta
        </h1>
        <div className="flex items-center gap-4 text-xs">
          <span className="text-primary-foreground/80">{eu.data?.email}</span>
          <span aria-hidden="true" className="h-4 w-px bg-primary-foreground/25" />
          <BarraCusto />
          <Button
            variant="ghost"
            size="sm"
            disabled={logout.isPending}
            onClick={sair}
            className="text-primary-foreground hover:bg-primary-foreground/10 hover:text-primary-foreground"
          >
            <LogOutIcon aria-hidden="true" />
            Sair
          </Button>
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[minmax(13rem,18%)_minmax(0,1fr)_minmax(20rem,32%)]">
        <aside className="min-h-0 border-r bg-sidebar">
          <ListaCasos selecionado={caso?.id ?? null} aoSelecionar={selecionar} />
        </aside>
        <div className="min-h-0 bg-background">
          {caso ? (
            <Conversa key={caso.id} caso={caso} aoAbrirFonte={setAberto} aoReceberFonte={receberFonte} />
          ) : (
            <div className="flex h-full flex-col items-center justify-center gap-2 px-8 text-center">
              <ScaleIcon aria-hidden="true" className="size-8 text-primary/30" />
              <p className="font-serif text-lg font-semibold text-primary">Nenhum caso aberto</p>
              <p className="max-w-sm text-sm text-muted-foreground">
                Crie um caso em “Novo caso” ou selecione um da lista para começar.
              </p>
            </div>
          )}
        </div>
        <aside aria-label="Fontes" className="min-h-0 border-l bg-sidebar">
          <PainelFontes ids={ids} conhecidos={aoVivo} aberto={aberto} aoAbrir={setAberto} />
        </aside>
      </main>

      <AvisoFixo />
    </div>
  )
}
