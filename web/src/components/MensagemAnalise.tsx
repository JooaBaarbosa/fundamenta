import { CopyIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { toast } from 'sonner'

import type { Analise, CitacaoVerificada, ItemCitado } from '@/api/tipos'
import { Button } from '@/components/ui/button'
import { idDaCitacao } from '@/lib/citacoes'

import { RodapeCitacoes, SeloDoTrecho, TextoComSelos } from './MensagemTexto'
import { SeloCitacao } from './SeloCitacao'

interface Props {
  analise: Analise
  markdown: string
  citacoes: CitacaoVerificada[] | null
  aoAbrirFonte: (id: number) => void
}

function Secao({ titulo, children }: { titulo: ReactNode; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5">
      <h4 className="font-serif text-[0.95rem] font-semibold text-primary">{titulo}</h4>
      {children}
    </section>
  )
}

const NADA = <p className="text-sm text-muted-foreground italic">Nada a registrar.</p>

type Selos = Pick<Props, 'citacoes' | 'aoAbrirFonte'>

function Lista({ itens, ...selos }: Selos & { itens: string[] }) {
  if (itens.length === 0) return NADA
  return (
    <ul className="flex list-disc flex-col gap-1 pl-5 marker:text-muted-foreground">
      {itens.map((t, i) => (
        <li key={i}>
          <TextoComSelos texto={t} {...selos} />
        </li>
      ))}
    </ul>
  )
}

function ListaCitada<T extends ItemCitado>({
  itens,
  texto,
  ...selos
}: Selos & { itens: T[]; texto: (i: T) => string }) {
  if (itens.length === 0) return NADA
  return (
    <ul className="flex list-disc flex-col gap-1.5 pl-5 marker:text-muted-foreground">
      {itens.map((item, i) => (
        <li key={i}>
          <TextoComSelos texto={texto(item)} {...selos} />
          {item.citacoes.map((c, j) => {
            const id = idDaCitacao(c)
            return id === null ? (
              <SeloCitacao key={j} selo={null} rotulo={c} />
            ) : (
              <SeloDoTrecho key={j} id={id} {...selos} />
            )
          })}
        </li>
      ))}
    </ul>
  )
}

export function MensagemAnalise({ analise, markdown, citacoes, aoAbrirFonte }: Props) {
  const selos = { citacoes, aoAbrirFonte }

  async function copiar() {
    try {
      await navigator.clipboard.writeText(markdown)
      toast.success('Análise copiada em Markdown.')
    } catch {
      toast.error('Não foi possível copiar a análise.')
    }
  }

  return (
    <article className="flex flex-col gap-4 text-[0.93rem] leading-relaxed text-foreground/90">
      <header className="flex items-center justify-between gap-2">
        <span className="text-[0.7rem] font-semibold tracking-[0.14em] text-muted-foreground uppercase">
          Análise do caso
        </span>
        <Button variant="outline" size="sm" onClick={copiar} disabled={!markdown}>
          <CopyIcon aria-hidden="true" />
          Copiar análise (.md)
        </Button>
      </header>

      <Secao titulo="Fatos relevantes">
        <Lista {...selos} itens={analise.fatos_relevantes} />
      </Secao>

      {analise.questoes_juridicas.map((q, n) => (
        <section
          key={n}
          className="flex flex-col gap-2 rounded-lg border-l-2 border-primary/70 bg-muted/50 py-2.5 pr-3 pl-3.5"
        >
          <h4 className="font-serif text-[0.98rem] leading-snug font-semibold text-primary">
            <span>Questão {n + 1}</span> <span aria-hidden="true">—</span>{' '}
            <span>{q.questao}</span>
          </h4>
          <div className="flex flex-col gap-1">
            <h5 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              Fundamentos
            </h5>
            <ListaCitada {...selos} itens={q.fundamentos} texto={(i) => i.afirmacao} />
          </div>
          {q.jurisprudencia.length > 0 && (
            <div className="flex flex-col gap-1">
              <h5 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                Jurisprudência
              </h5>
              <ListaCitada {...selos} itens={q.jurisprudencia} texto={(i) => i.tese} />
            </div>
          )}
        </section>
      ))}

      <Secao titulo="Teses possíveis">
        <Lista {...selos} itens={analise.teses_possiveis} />
      </Secao>
      <Secao titulo="Riscos e contrapontos">
        <ListaCitada {...selos} itens={analise.riscos_e_contrapontos} texto={(i) => i.texto} />
      </Secao>
      <Secao titulo="Informações faltantes">
        <Lista {...selos} itens={analise.informacoes_faltantes} />
      </Secao>
      <Secao titulo="Próximos passos">
        <Lista {...selos} itens={analise.proximos_passos} />
      </Secao>

      <RodapeCitacoes {...selos} />
    </article>
  )
}
