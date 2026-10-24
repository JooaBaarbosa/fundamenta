import { Fragment, type ReactNode } from 'react'

import type { CitacaoVerificada } from '@/api/tipos'
import { citacaoDoTrecho, resumoCitacoes, segmentar } from '@/lib/citacoes'
import { cn } from '@/lib/utils'

import { SeloCitacao } from './SeloCitacao'

interface PropsSelos {
  /** Relatório do verificador; `null` enquanto não chegou (selos neutros). */
  citacoes: CitacaoVerificada[] | null
  aoAbrirFonte: (id: number) => void
}

/** Selo de um marcador `[T123]`, com o estado vindo do relatório de citações. */
export function SeloDoTrecho({ id, citacoes, aoAbrirFonte }: PropsSelos & { id: number }) {
  const c = citacaoDoTrecho(citacoes, id)
  return (
    <SeloCitacao
      selo={citacoes === null ? null : (c?.selo ?? null)}
      rotulo={c?.rotulo ?? `T${id}`}
      onClick={() => aoAbrirFonte(id)}
    />
  )
}

function negrito(texto: string, chave: string): ReactNode[] {
  return texto.split(/(\*\*[^*]+\*\*)/g).map((parte, i) =>
    parte.startsWith('**') && parte.endsWith('**') && parte.length > 4 ? (
      <strong key={`${chave}-${i}`} className="font-semibold text-foreground">
        {parte.slice(2, -2)}
      </strong>
    ) : (
      parte
    ),
  )
}

/** Texto em linha: `**negrito**` e marcadores `[T123]` viram selos clicáveis. */
export function TextoComSelos({ texto, citacoes, aoAbrirFonte }: PropsSelos & { texto: string }) {
  return (
    <>
      {segmentar(texto).map((s, i) =>
        s.tipo === 'marcador' ? (
          <SeloDoTrecho key={i} id={s.id} citacoes={citacoes} aoAbrirFonte={aoAbrirFonte} />
        ) : (
          <Fragment key={i}>{negrito(s.texto, String(i))}</Fragment>
        ),
      )}
    </>
  )
}

type Bloco =
  | { tipo: 'paragrafo'; linhas: string[] }
  | { tipo: 'lista'; ordenada: boolean; itens: string[] }
  | { tipo: 'titulo'; texto: string }

const ITEM = /^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/

function blocos(texto: string): Bloco[] {
  const resultado: Bloco[] = []
  for (const linha of texto.split('\n')) {
    const ultimo = resultado.at(-1)
    const item = ITEM.exec(linha)
    const titulo = /^#{1,6}\s+(.*)$/.exec(linha)
    if (linha.trim() === '') {
      resultado.push({ tipo: 'paragrafo', linhas: [] })
    } else if (titulo) {
      resultado.push({ tipo: 'titulo', texto: titulo[1] })
    } else if (item) {
      const ordenada = item[1] !== undefined
      if (ultimo?.tipo === 'lista' && ultimo.ordenada === ordenada) ultimo.itens.push(item[2])
      else resultado.push({ tipo: 'lista', ordenada, itens: [item[2]] })
    } else if (ultimo?.tipo === 'paragrafo') {
      ultimo.linhas.push(linha)
    } else {
      resultado.push({ tipo: 'paragrafo', linhas: [linha] })
    }
  }
  return resultado.filter((b) => b.tipo !== 'paragrafo' || b.linhas.length > 0)
}

/** Citações encontradas pelo verificador no texto corrido (sem marcador `[T…]`) + resumo. */
export function RodapeCitacoes({ citacoes, aoAbrirFonte }: PropsSelos) {
  if (citacoes === null || citacoes.length === 0) return null
  const porTexto = citacoes.filter((c) => c.origem === 'texto')
  return (
    <div className="mt-3 flex flex-col gap-1.5 border-t border-dashed pt-2.5">
      {porTexto.length > 0 && (
        <div className="flex flex-wrap items-center gap-y-1 text-xs text-muted-foreground">
          <span className="mr-1">Também citadas no texto:</span>
          {porTexto.map((c, i) => (
            <SeloCitacao
              key={i}
              selo={c.selo}
              rotulo={c.rotulo}
              onClick={c.trecho_id !== null ? () => aoAbrirFonte(c.trecho_id!) : undefined}
            />
          ))}
        </div>
      )}
      <p className="text-xs font-medium text-muted-foreground tabular-nums">
        {resumoCitacoes(citacoes)}
      </p>
    </div>
  )
}

interface Props extends PropsSelos {
  texto: string
  /** Mostra o cursor piscando no fim enquanto o texto chega. */
  emAndamento?: boolean
}

/** Resposta do modo pergunta: parágrafos, listas e títulos simples, com selos. */
export function MensagemTexto({ texto, citacoes, aoAbrirFonte, emAndamento = false }: Props) {
  const lista = blocos(texto)
  const cursor = emAndamento && (
    <span
      aria-hidden="true"
      className="ml-0.5 inline-block h-4 w-1.5 translate-y-0.5 rounded-sm motion-safe:animate-pulse bg-primary/60"
    />
  )
  const selos = { citacoes, aoAbrirFonte }
  return (
    <div className="flex flex-col gap-2.5 text-[0.93rem] leading-relaxed text-foreground/90">
      {lista.map((b, i) => {
        const fim = i === lista.length - 1 ? cursor : null
        if (b.tipo === 'titulo') {
          return (
            <h4 key={i} className="mt-1 font-serif text-base font-semibold text-primary">
              <TextoComSelos texto={b.texto} {...selos} />
              {fim}
            </h4>
          )
        }
        if (b.tipo === 'lista') {
          const Lista = b.ordenada ? 'ol' : 'ul'
          return (
            <Lista
              key={i}
              className={cn('flex flex-col gap-1 pl-5', b.ordenada ? 'list-decimal' : 'list-disc')}
            >
              {b.itens.map((item, j) => (
                <li key={j} className="pl-0.5 marker:text-muted-foreground">
                  <TextoComSelos texto={item} {...selos} />
                  {j === b.itens.length - 1 ? fim : null}
                </li>
              ))}
            </Lista>
          )
        }
        return (
          <p key={i} className="whitespace-pre-line">
            <TextoComSelos texto={b.linhas.join('\n')} {...selos} />
            {fim}
          </p>
        )
      })}
      {lista.length === 0 && cursor}
      {!emAndamento && <RodapeCitacoes {...selos} />}
    </div>
  )
}
