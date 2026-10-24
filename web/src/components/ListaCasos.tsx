import {
  ArchiveIcon,
  ArchiveRestoreIcon,
  PencilIcon,
  PlusIcon,
  SearchIcon,
  Trash2Icon,
} from 'lucide-react'
import { useDeferredValue, useEffect, useId, useState, type FormEvent } from 'react'
import { toast } from 'sonner'

import { useEu } from '@/api/auth'
import type { ErroApi } from '@/api/cliente'
import { useAtualizarCaso, useCasos, useCriarCaso, useExcluirCaso } from '@/api/mesa'
import type { Caso } from '@/api/tipos'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { ehCasoDemo } from '@/lib/demo'
import { cn } from '@/lib/utils'

import { SeloDemo } from './SeloDemo'

interface Props {
  selecionado: number | null
  aoSelecionar: (caso: Caso | null) => void
}

type Edicao = { id: number; acao: 'renomear' | 'excluir' } | null

const avisarErro = (erro: ErroApi) => toast.error(erro.mensagem)

function dataCurta(iso: string): string {
  return new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })
}

function FormTitulo({
  inicial,
  rotulo,
  rotuloEnvio,
  enviando,
  aoEnviar,
  aoCancelar,
}: {
  inicial: string
  rotulo: string
  rotuloEnvio: string
  enviando: boolean
  aoEnviar: (titulo: string) => void
  aoCancelar: () => void
}) {
  const [titulo, setTitulo] = useState(inicial)
  const id = useId()

  function enviar(e: FormEvent) {
    e.preventDefault()
    if (titulo.trim()) aoEnviar(titulo.trim())
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-1.5 rounded-lg border bg-card p-2 shadow-xs">
      <label htmlFor={id} className="sr-only">
        {rotulo}
      </label>
      <Input
        id={id}
        autoFocus
        value={titulo}
        maxLength={200}
        placeholder="Ex.: Gestante em contrato de experiência"
        onChange={(e) => setTitulo(e.target.value)}
        onKeyDown={(e) => e.key === 'Escape' && aoCancelar()}
        className="h-8 text-sm"
      />
      <div className="flex justify-end gap-1.5">
        <Button type="button" variant="ghost" size="xs" onClick={aoCancelar}>
          Cancelar
        </Button>
        <Button type="submit" size="xs" disabled={enviando || !titulo.trim()}>
          {rotuloEnvio}
        </Button>
      </div>
    </form>
  )
}

export function ListaCasos({ selecionado, aoSelecionar }: Props) {
  const [busca, setBusca] = useState('')
  const q = useDeferredValue(busca.trim())
  const [arquivados, setArquivados] = useState(false)
  const [criando, setCriando] = useState(false)
  const [edicao, setEdicao] = useState<Edicao>(null)
  const casos = useCasos(q, arquivados)
  const eu = useEu()
  const criar = useCriarCaso()
  const atualizar = useAtualizarCaso()
  const excluir = useExcluirCaso()
  const idArquivados = useId()

  const lista = casos.data ?? []
  const primeiro = lista[0]
  useEffect(() => {
    // abre o caso mais recente quando nada está selecionado (ex.: ao entrar)
    if (selecionado === null && !q && primeiro && !primeiro.arquivado) aoSelecionar(primeiro)
  }, [selecionado, q, primeiro, aoSelecionar])

  function novo(titulo: string) {
    criar.mutate(titulo, {
      onSuccess: (caso) => {
        setCriando(false)
        aoSelecionar(caso)
      },
      onError: avisarErro,
    })
  }

  function renomear(caso: Caso, titulo: string) {
    atualizar.mutate(
      { id: caso.id, titulo },
      {
        onSuccess: (atualizado) => {
          setEdicao(null)
          if (atualizado.id === selecionado) aoSelecionar(atualizado)
        },
        onError: avisarErro,
      },
    )
  }

  function alternarArquivo(caso: Caso) {
    atualizar.mutate(
      { id: caso.id, arquivado: !caso.arquivado },
      {
        onSuccess: (atualizado) => {
          toast.success(atualizado.arquivado ? 'Caso arquivado.' : 'Caso restaurado.')
          if (atualizado.id === selecionado && atualizado.arquivado && !arquivados) aoSelecionar(null)
        },
        onError: avisarErro,
      },
    )
  }

  function remover(caso: Caso) {
    excluir.mutate(caso.id, {
      onSuccess: () => {
        setEdicao(null)
        toast.success('Caso excluído.')
        if (caso.id === selecionado) aoSelecionar(null)
      },
      onError: avisarErro,
    })
  }

  return (
    <nav aria-label="Casos" className="flex h-full min-h-0 flex-col">
      <div className="flex flex-col gap-2.5 border-b px-3 py-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-primary">Casos</h2>
          <Button size="sm" onClick={() => setCriando(true)} disabled={criando}>
            <PlusIcon aria-hidden="true" />
            Novo caso
          </Button>
        </div>
        {criando && (
          <FormTitulo
            inicial=""
            rotulo="Título do novo caso"
            rotuloEnvio="Criar"
            enviando={criar.isPending}
            aoEnviar={novo}
            aoCancelar={() => setCriando(false)}
          />
        )}
        <div className="relative">
          <SearchIcon
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            type="search"
            aria-label="Buscar casos"
            placeholder="Buscar casos…"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            className="h-8 pl-8 text-sm"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
        {casos.isPending && <p className="px-2 py-1 text-xs text-muted-foreground">Carregando casos…</p>}
        {casos.isError && (
          <p role="alert" className="px-2 py-1 text-xs text-destructive">
            {casos.error.mensagem}
          </p>
        )}
        {casos.isSuccess && lista.length === 0 && (
          <p className="px-2 py-3 text-xs leading-relaxed text-muted-foreground">
            {q ? 'Nenhum caso encontrado.' : 'Nenhum caso ainda. Crie o primeiro em “Novo caso”.'}
          </p>
        )}
        <ul className="flex flex-col gap-0.5">
          {lista.map((caso) => {
            const ativo = caso.id === selecionado
            if (edicao?.id === caso.id && edicao.acao === 'renomear') {
              return (
                <li key={caso.id}>
                  <FormTitulo
                    inicial={caso.titulo}
                    rotulo="Novo título do caso"
                    rotuloEnvio="Salvar"
                    enviando={atualizar.isPending}
                    aoEnviar={(t) => renomear(caso, t)}
                    aoCancelar={() => setEdicao(null)}
                  />
                </li>
              )
            }
            if (edicao?.id === caso.id && edicao.acao === 'excluir') {
              return (
                <li
                  key={caso.id}
                  role="group"
                  aria-label={`Confirmar exclusão de ${caso.titulo}`}
                  className="flex flex-col gap-2 rounded-lg border border-destructive/30 bg-destructive/5 p-2.5"
                >
                  <p className="text-xs leading-snug">
                    Excluir <strong className="font-semibold">{caso.titulo}</strong> e toda a conversa?
                    Não dá para desfazer.
                  </p>
                  <div className="flex justify-end gap-1.5">
                    <Button variant="ghost" size="xs" onClick={() => setEdicao(null)}>
                      Cancelar
                    </Button>
                    <Button
                      variant="destructive"
                      size="xs"
                      disabled={excluir.isPending}
                      onClick={() => remover(caso)}
                    >
                      Excluir
                    </Button>
                  </div>
                </li>
              )
            }
            return (
              <li
                key={caso.id}
                className={cn(
                  'group relative flex items-center rounded-lg transition-colors',
                  ativo ? 'bg-accent' : 'hover:bg-muted',
                )}
              >
                {ativo && (
                  <span aria-hidden="true" className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-primary" />
                )}
                <button
                  type="button"
                  aria-current={ativo ? 'true' : undefined}
                  onClick={() => aoSelecionar(caso)}
                  className="flex min-w-0 flex-1 flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                >
                  <span
                    className={cn(
                      'line-clamp-2 text-[0.83rem] leading-snug',
                      ativo ? 'font-semibold text-primary' : 'text-foreground/85',
                    )}
                  >
                    {caso.titulo}
                  </span>
                  <span className="flex flex-wrap items-center gap-1.5 text-[0.68rem] text-muted-foreground">
                    {ehCasoDemo(caso, eu.data?.email) && <SeloDemo />}
                    <span>
                      {caso.arquivado ? 'arquivado · ' : ''}
                      {dataCurta(caso.atualizado_em)}
                    </span>
                  </span>
                </button>
                <div className="flex shrink-0 items-center pr-1 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Renomear ${caso.titulo}`}
                    title="Renomear"
                    onClick={() => setEdicao({ id: caso.id, acao: 'renomear' })}
                  >
                    <PencilIcon aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`${caso.arquivado ? 'Desarquivar' : 'Arquivar'} ${caso.titulo}`}
                    title={caso.arquivado ? 'Desarquivar' : 'Arquivar'}
                    onClick={() => alternarArquivo(caso)}
                  >
                    {caso.arquivado ? <ArchiveRestoreIcon aria-hidden="true" /> : <ArchiveIcon aria-hidden="true" />}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Excluir ${caso.titulo}`}
                    title="Excluir"
                    className="hover:text-destructive"
                    onClick={() => setEdicao({ id: caso.id, acao: 'excluir' })}
                  >
                    <Trash2Icon aria-hidden="true" />
                  </Button>
                </div>
              </li>
            )
          })}
        </ul>
      </div>

      <label className="flex cursor-pointer items-center gap-2 border-t px-3 py-2.5 text-xs text-muted-foreground select-none">
        <Checkbox
          aria-labelledby={idArquivados}
          checked={arquivados}
          onCheckedChange={(v: boolean) => setArquivados(v)}
        />
        <span id={idArquivados}>Mostrar arquivados</span>
      </label>
    </nav>
  )
}
