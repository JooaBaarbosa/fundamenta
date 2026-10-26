import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'

function renderizar(rota: string) {
  const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={cliente}>
      <MemoryRouter initialEntries={[rota]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function json(status: number, corpo: unknown): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('páginas públicas de privacidade e termos', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    // sem sessão: as páginas legais não dependem de login
    fetchMock.mockResolvedValue(json(401, { detail: 'Não autenticado.' }))
  })

  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('/privacidade abre sem login e explica onde ficam os dados', async () => {
    renderizar('/privacidade')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Política de privacidade' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Postgres/)).toBeInTheDocument()
    expect(screen.getAllByText(/Anthropic/).length).toBeGreaterThan(0)
  })

  it('/termos abre sem login e diz que não é aconselhamento jurídico', async () => {
    renderizar('/termos')

    expect(await screen.findByRole('heading', { level: 1, name: 'Termos de uso' })).toBeInTheDocument()
    expect(screen.getByText(/não é aconselhamento jurídico/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'ctresb/leis' })).toHaveAttribute(
      'href',
      'https://github.com/ctresb/leis',
    )
  })

  it.each(['/login', '/cadastro'])('%s tem rodapé com os dois links e diz o que é', async (rota) => {
    renderizar(rota)

    const rodape = await screen.findByRole('contentinfo')
    expect(within(rodape).getByRole('link', { name: 'Política de privacidade' })).toHaveAttribute(
      'href',
      '/privacidade',
    )
    expect(within(rodape).getByRole('link', { name: 'Termos de uso' })).toHaveAttribute(
      'href',
      '/termos',
    )
    expect(
      screen.getByText('Assistente de pesquisa jurídica com citações verificadas, para advogados.'),
    ).toBeInTheDocument()
  })

  it('a mesa de trabalho também tem o rodapé, junto do aviso fixo', async () => {
    fetchMock.mockImplementation(async (url) => {
      const u = String(url)
      if (u.startsWith('/api/casos')) return json(200, [])
      if (u === '/api/uso')
        return json(200, {
          usado_usuario: '0',
          teto_usuario: '1',
          usado_global: '0',
          teto_global: '5',
        })
      return json(200, { id: 1, email: 'ana@exemplo.com' })
    })
    renderizar('/')

    const rodape = await screen.findByRole('contentinfo')
    expect(within(rodape).getByRole('link', { name: 'Termos de uso' })).toBeInTheDocument()
    expect(within(rodape).getByText(/Conteúdo informativo gerado por IA/)).toBeInTheDocument()
  })
})
