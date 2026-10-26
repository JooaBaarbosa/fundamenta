import { useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangleIcon,
  BookOpenIcon,
  LoaderCircleIcon,
  PenLineIcon,
  ScaleIcon,
  SearchIcon,
  SendHorizontalIcon,
} from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'

import { useEu } from '@/api/auth'
import { ErroApi } from '@/api/cliente'
import { chaves, useMensagens } from '@/api/mesa'
import type { Analise, Caso, CitacaoVerificada, Mensagem, ModoMensagem, TrechoRecuperado } from '@/api/tipos'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { ehCasoDemo } from '@/lib/demo'
import { formatarMilhar, formatarUsd, nomeModelo } from '@/lib/formato'
import { enviarMensagem } from '@/lib/sse'
import { aplicarEvento, falharTurno, novoTurno, type Turno } from '@/lib/turno'
import { cn } from '@/lib/utils'

import { MensagemAnalise } from './MensagemAnalise'
import { MensagemTexto } from './MensagemTexto'
import { SeloDemo } from './SeloDemo'

interface Props {
  caso: Caso
  aoAbrirFonte: (id: number) => void
  /** Cada trecho recuperado ao vivo (evento `fonte`), para o painel de fontes. */
  aoReceberFonte: (trecho: TrechoRecuperado) => void
}

const LIMITE = 20_000
const INTERROMPIDA = 'A resposta foi interrompida antes de terminar. Tente novamente.'
const MODELO = { padrao: 'claude-haiku-5-5', aprofundado: 'claude-sonnet-5-5' }

function movimentoReduzido(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

function BalaoUsuario({ texto, modo }: { texto: string; modo: string }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[0.68rem] font-semibold tracking-[0.12em] text-muted-foreground uppercase">
        Você · {modo === 'caso' ? 'Análise de caso' : 'Pergunta'}
      </span>
      <div className="rounded-lg border bg-secondary/70 px-3.5 py-2.5 text-[0.93rem] leading-relaxed whitespace-pre-line text-foreground">
        {texto}
      </div>
    </div>
  )
}

function iconeStatus(texto: string) {
  if (texto.startsWith('buscando')) return SearchIcon
  if (texto.startsWith('lendo')) return BookOpenIcon
  return PenLineIcon
}

function LinhasStatus({ linhas, ativo }: { linhas: string[]; ativo: boolean }) {
  if (linhas.length === 0) return null
  return (
    <ol aria-label="Etapas da pesquisa" className="flex flex-col gap-1 border-l pl-3 text-xs text-muted-foreground">
      {linhas.map((l, i) => {
        const Icone = ativo && i === linhas.length - 1 ? LoaderCircleIcon : iconeStatus(l)
        return (
          <li key={i} className="flex items-center gap-1.5">
            <Icone
              aria-hidden="true"
              className={cn('size-3.5 shrink-0', ativo && i === linhas.length - 1 && 'motion-safe:animate-spin')}
            />
            <span>{l}</span>
          </li>
        )
      })}
    </ol>
  )
}

interface Resposta {
  modo: string
  texto: string | null
  analise: { analise: Analise; markdown: string } | null
  citacoes: CitacaoVerificada[] | null
  erro: string | null
  incompleta?: boolean
  emAndamento?: boolean
  status?: string[]
  meta?: string | null
}

function RespostaAssistente({ r, aoAbrirFonte }: { r: Resposta; aoAbrirFonte: (id: number) => void }) {
  const aguardando = r.emAndamento && !r.texto && !r.analise
  return (
    <div className="flex flex-col gap-2">
      <span className="flex items-center gap-1.5 text-[0.68rem] font-semibold tracking-[0.12em] text-primary uppercase">
        <ScaleIcon aria-hidden="true" className="size-3.5" />
        Fundamenta
      </span>
      <LinhasStatus linhas={r.status ?? []} ativo={!!aguardando} />
      {aguardando && (
        <div aria-live="polite" className="flex flex-col gap-2 py-1">
          <span className="text-xs text-muted-foreground">
            {r.modo === 'caso' ? 'Pesquisando o acervo e redigindo a análise…' : 'Pesquisando o acervo…'}
          </span>
          <div className="h-2.5 w-3/4 rounded bg-muted motion-safe:animate-pulse" />
          <div className="h-2.5 w-1/2 rounded bg-muted motion-safe:animate-pulse" />
        </div>
      )}
      {r.analise ? (
        <MensagemAnalise
          analise={r.analise.analise}
          markdown={r.analise.markdown}
          citacoes={r.citacoes}
          aoAbrirFonte={aoAbrirFonte}
        />
      ) : (
        r.texto && (
          <MensagemTexto
            texto={r.texto}
            citacoes={r.emAndamento ? null : r.citacoes}
            aoAbrirFonte={aoAbrirFonte}
            emAndamento={r.emAndamento}
          />
        )
      )}
      {r.incompleta && (
        <p className="text-xs text-amber-800">
          Resposta incompleta: o modelo atingiu o limite de tamanho.
        </p>
      )}
      {r.erro && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
        >
          <AlertTriangleIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <p>{r.erro}</p>
        </div>
      )}
      {r.meta && <p className="text-[0.7rem] text-muted-foreground tabular-nums">{r.meta}</p>}
    </div>
  )
}

function meta(modelo: string | null, custoUsd: string, tokens?: number): string {
  const partes = [nomeModelo(modelo), `US$ ${formatarUsd(custoUsd)}`]
  if (tokens) partes.push(`${formatarMilhar(tokens)} tokens`)
  return partes.filter(Boolean).join(' · ')
}

/** Converte uma resposta gravada no mesmo formato da resposta ao vivo. */
function respostaGravada(m: Mensagem): Resposta {
  const c = m.conteudo as {
    texto?: string
    analise?: Analise | null
    markdown?: string | null
    erro?: { mensagem?: string }
  }
  return {
    modo: m.modo,
    texto: c.texto ?? null,
    analise: c.analise ? { analise: c.analise, markdown: c.markdown ?? '' } : null,
    citacoes: m.citacoes,
    erro: m.status === 'erro' ? (c.erro?.mensagem ?? 'A resposta não foi concluída.') : null,
    incompleta: m.status === 'incompleto',
    meta: meta(m.modelo, m.custo_usd),
  }
}

function respostaAoVivo(t: Turno): Resposta {
  return {
    modo: t.modo,
    texto: t.texto || null,
    analise: t.analise,
    citacoes: t.citacoes,
    erro: t.erro,
    emAndamento: t.emAndamento,
    status: t.status,
    meta: t.concluido
      ? meta(t.aprofundado ? MODELO.aprofundado : MODELO.padrao, t.concluido.custoUsd, t.concluido.tokens)
      : null,
  }
}

export function Conversa({ caso, aoAbrirFonte, aoReceberFonte }: Props) {
  const cliente = useQueryClient()
  const eu = useEu()
  const mensagens = useMensagens(caso.id)
  const [modo, setModo] = useState<ModoMensagem>('pergunta')
  const [aprofundado, setAprofundado] = useState(false)
  const [rascunho, setRascunho] = useState('')
  const [turno, setTurno] = useState<Turno | null>(null)
  const controle = useRef<AbortController | null>(null)
  const enviando = useRef(false)
  const fim = useRef<HTMLDivElement>(null)
  const idAprofundado = useId()

  useEffect(() => () => controle.current?.abort(), [])

  const historico = mensagens.data ?? []
  const turnoGravado =
    turno?.concluido != null && historico.some((m) => m.id === turno.concluido!.mensagemId)
  const turnoVisivel = turno && !turnoGravado ? turno : null
  const ocupado = turno?.emAndamento ?? false

  useEffect(() => {
    fim.current?.scrollIntoView?.({ block: 'end', behavior: movimentoReduzido() ? 'auto' : 'smooth' })
  }, [historico.length, turnoVisivel])

  async function enviar() {
    const texto = rascunho.trim()
    // `ocupado` só muda no próximo render: o ref barra um segundo Ctrl+Enter imediato
    if (!texto || ocupado || enviando.current) return
    enviando.current = true
    const abortar = new AbortController()
    controle.current = abortar
    setRascunho('')
    setTurno(novoTurno(texto, modo, aprofundado))
    let concluiu = false
    let abortada = false
    try {
      await enviarMensagem(
        caso.id,
        { texto, modo, aprofundado },
        (e) => {
          if (e.evento === 'fonte') aoReceberFonte(e.dados)
          if (e.evento === 'done') concluiu = true
          setTurno((t) => (t ? aplicarEvento(t, e) : t))
        },
        abortar.signal,
      )
      if (!concluiu) setTurno((t) => (t ? falharTurno(t, INTERROMPIDA) : t))
    } catch (erro) {
      abortada = abortar.signal.aborted
      if (abortada) return
      const mensagem = erro instanceof ErroApi ? erro.mensagem : INTERROMPIDA
      setTurno((t) => (t ? falharTurno(t, mensagem) : t))
      if (erro instanceof ErroApi && erro.status !== 0) setRascunho((r) => r || texto)
    } finally {
      enviando.current = false
      // qualquer fim que não seja o abandono da tela: o servidor pode ter gravado algo e gasto
      if (!abortada) {
        void cliente.invalidateQueries({ queryKey: chaves.mensagens(caso.id) })
        void cliente.invalidateQueries({ queryKey: chaves.uso })
        void cliente.invalidateQueries({ queryKey: chaves.casos })
      }
    }
  }

  function aoSubmeter(e: FormEvent) {
    e.preventDefault()
    void enviar()
  }

  function aoTeclar(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      void enviar()
    }
  }

  const vazio = mensagens.isSuccess && historico.length === 0 && !turnoVisivel

  return (
    <section aria-label="Conversa" className="flex h-full min-h-0 flex-col">
      <header className="flex items-center gap-3 border-b px-6 py-3">
        <h2 className="truncate font-serif text-lg font-semibold text-primary">{caso.titulo}</h2>
        {ehCasoDemo(caso, eu.data?.email) && <SeloDemo />}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5" aria-live="off">
        <div className="mx-auto flex max-w-3xl flex-col gap-6">
          {mensagens.isPending && <p className="text-sm text-muted-foreground">Carregando a conversa…</p>}
          {mensagens.isError && (
            <p role="alert" className="text-sm text-destructive">
              {mensagens.error.mensagem}
            </p>
          )}
          {vazio && (
            <div className="rounded-xl border border-dashed bg-muted/30 px-5 py-6 text-sm text-muted-foreground">
              <p className="font-serif text-base font-semibold text-primary">Comece por aqui</p>
              <p className="mt-1.5 leading-relaxed">
                Em <strong className="text-foreground">Pergunta</strong>, tire dúvidas pontuais sobre a
                legislação e a jurisprudência do acervo. Em{' '}
                <strong className="text-foreground">Analisar caso</strong>, descreva os fatos do cliente
                e receba uma análise estruturada, com cada citação verificada.
              </p>
            </div>
          )}
          {historico.map((m) =>
            m.papel === 'usuario' ? (
              <BalaoUsuario key={m.id} texto={String(m.conteudo.texto ?? '')} modo={m.modo} />
            ) : (
              <RespostaAssistente key={m.id} r={respostaGravada(m)} aoAbrirFonte={aoAbrirFonte} />
            ),
          )}
          {turnoVisivel && (
            <>
              <BalaoUsuario texto={turnoVisivel.pergunta} modo={turnoVisivel.modo} />
              <RespostaAssistente r={respostaAoVivo(turnoVisivel)} aoAbrirFonte={aoAbrirFonte} />
            </>
          )}
          <div ref={fim} />
        </div>
      </div>

      <form onSubmit={aoSubmeter} className="border-t bg-card px-6 pt-3 pb-4">
        <div className="mx-auto flex max-w-3xl flex-col gap-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <ToggleGroup
              aria-label="Modo da mensagem"
              value={[modo]}
              onValueChange={(v: string[]) => v[0] && setModo(v[0] as ModoMensagem)}
              spacing={0}
              variant="outline"
              size="sm"
            >
              <ToggleGroupItem
                value="pergunta"
                className="aria-pressed:bg-primary aria-pressed:text-primary-foreground"
              >
                Pergunta
              </ToggleGroupItem>
              <ToggleGroupItem
                value="caso"
                className="aria-pressed:bg-primary aria-pressed:text-primary-foreground"
              >
                Analisar caso
              </ToggleGroupItem>
            </ToggleGroup>
            <label className="flex cursor-pointer items-center gap-2 text-sm select-none">
              <Checkbox
                aria-labelledby={idAprofundado}
                checked={aprofundado}
                onCheckedChange={(v: boolean) => setAprofundado(v)}
              />
              <span id={idAprofundado}>Modo aprofundado</span>
              <span className="text-xs text-muted-foreground">(Sonnet 5.5, mais lento)</span>
            </label>
          </div>
          <div className="relative rounded-lg border bg-background shadow-xs transition-colors focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30">
            <label htmlFor="mensagem" className="sr-only">
              Mensagem
            </label>
            <textarea
              id="mensagem"
              value={rascunho}
              onChange={(e) => setRascunho(e.target.value)}
              onKeyDown={aoTeclar}
              rows={3}
              placeholder={
                modo === 'caso'
                  ? 'Descreva os fatos do caso: partes, datas, o que aconteceu e o que o cliente quer…'
                  : 'Pergunte algo sobre este caso ou sobre a legislação…'
              }
              className="block max-h-60 min-h-20 w-full resize-y rounded-lg bg-transparent px-3.5 pt-2.5 pb-10 text-[0.93rem] leading-relaxed outline-none placeholder:text-muted-foreground/80"
            />
            <div className="absolute right-2 bottom-2 left-3.5 flex items-center justify-between gap-2">
              <span
                className={cn(
                  'text-[0.7rem] text-muted-foreground tabular-nums',
                  rascunho.length > LIMITE && 'font-medium text-destructive',
                )}
              >
                {rascunho.length > 1000
                  ? `${formatarMilhar(rascunho.length)} / ${formatarMilhar(LIMITE)}`
                  : 'Ctrl + Enter para enviar'}
              </span>
              <Button type="submit" size="sm" disabled={ocupado || rascunho.trim() === ''}>
                {ocupado ? (
                  <LoaderCircleIcon aria-hidden="true" className="motion-safe:animate-spin" />
                ) : (
                  <SendHorizontalIcon aria-hidden="true" />
                )}
                Enviar
              </Button>
            </div>
          </div>
        </div>
      </form>
    </section>
  )
}
