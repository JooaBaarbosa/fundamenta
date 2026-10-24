import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { TrechoRecuperado } from '@/api/tipos'

import { PainelFontes } from './PainelFontes'

function trecho(id: number, rotulo: string, texto: string): TrechoRecuperado {
  return {
    id,
    norma_urn: 'urn:lex:br:federal:decreto.lei:1943;5452',
    titulo_norma: 'CLT',
    rotulo,
    rotulo_chave: rotulo.toLowerCase(),
    caminho: 'Título III › Capítulo III › Seção V',
    texto,
    revogado: false,
    fonte_url: 'https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm',
    tipo_fonte: 'legislacao',
    tribunal: null,
  }
}

const t1 = trecho(1, 'Art. 391', 'Não constitui justo motivo para a rescisão…')
const t2 = trecho(2, 'Art. 391-A', 'A confirmação do estado de gravidez…')
const AVISO =
  'Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial e o Diário Oficial.'

function json(corpo: unknown): Response {
  return new Response(JSON.stringify(corpo), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

function Harness() {
  const [aberto, setAberto] = useState<number | null>(null)
  return (
    <PainelFontes
      ids={[1]}
      conhecidos={new Map([[1, t1]])}
      aberto={aberto}
      aoAbrir={setAberto}
    />
  )
}

describe('PainelFontes', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockImplementation(async (url) => {
      switch (String(url)) {
        case '/api/acervo/trechos/1':
          return json({ ...t1, aviso: AVISO })
        case '/api/acervo/trechos/1/vizinhos':
          return json({ anterior: null, proximo: t2 })
        case '/api/acervo/trechos/2':
          return json({ ...t2, aviso: AVISO })
        case '/api/acervo/trechos/2/vizinhos':
          return json({ anterior: t1, proximo: null })
        default:
          return new Response(null, { status: 404 })
      }
    })
  })

  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('abre o trecho, mostra o link oficial e navega para o próximo', async () => {
    const usuario = userEvent.setup()
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <Harness />
      </QueryClientProvider>,
    )

    expect(screen.getByText('Fontes (1)')).toBeInTheDocument()
    await usuario.click(screen.getByRole('button', { name: /CLT, Art\. 391/ }))

    expect(await screen.findByText('Não constitui justo motivo para a rescisão…')).toBeInTheDocument()
    expect(screen.getByText('Título III › Capítulo III › Seção V')).toBeInTheDocument()
    expect(screen.getByText('vigente')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /fonte oficial/ })
    expect(link).toHaveAttribute('href', t1.fonte_url)
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'))
    expect(link).toHaveTextContent(/^fonte oficial$/)
    expect(link.querySelector('svg')).toHaveClass('lucide-external-link')
    expect(screen.getByText('vigente')).not.toHaveClass('rounded-full')
    expect(screen.getByRole('button', { name: /Anterior/ })).toBeDisabled()

    await usuario.click(await screen.findByRole('button', { name: /Próximo: Art\. 391-A/ }))

    expect(await screen.findByText('A confirmação do estado de gravidez…')).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /Anterior: Art\. 391/ })).toBeEnabled()
  })
})
