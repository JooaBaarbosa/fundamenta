import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App'

function resposta(status: number, corpo?: unknown): Response {
  return new Response(corpo === undefined ? null : JSON.stringify(corpo), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const USUARIO = { id: 1, email: 'ana@exemplo.com' }
const USO = { usado_usuario: '0.42', teto_usuario: '5.00', usado_global: '0.42', teto_global: '20.00' }

/** Resposta padrão da mesa de trabalho: usuário logado, sem casos. */
function respostaDaMesa(url: string): Response {
  if (url.startsWith('/api/casos')) return resposta(200, [])
  if (url === '/api/uso') return resposta(200, USO)
  return resposta(200, USUARIO)
}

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

async function preencherEEnviar() {
  const usuario = userEvent.setup()
  await usuario.type(screen.getByLabelText('E-mail'), 'ana@exemplo.com')
  await usuario.type(screen.getByLabelText('Senha'), 'senha-segura')
  await usuario.click(screen.getByRole('button', { name: 'Entrar' }))
}

describe('Login', () => {
  const fetchMock = vi.fn<typeof fetch>()

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    fetchMock.mockReset()
    vi.unstubAllGlobals()
  })

  it('navega para / após login com sucesso', async () => {
    fetchMock.mockImplementation(async (url) => respostaDaMesa(String(url)))
    renderizar('/login')

    await preencherEEnviar()

    expect(await screen.findByText('ana@exemplo.com')).toBeInTheDocument()
    expect(await screen.findByText('US$ 0,42 / 5,00')).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/auth/login')
    expect(init?.credentials).toBe('include')
    expect(JSON.parse(init?.body as string)).toEqual({
      email: 'ana@exemplo.com',
      senha: 'senha-segura',
    })
  })

  it('mostra a mensagem do servidor em 401', async () => {
    fetchMock.mockResolvedValue(resposta(401, { detail: 'E-mail ou senha inválidos.' }))
    renderizar('/login')

    await preencherEEnviar()

    expect(await screen.findByText('E-mail ou senha inválidos.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Entrar' })).toBeEnabled()
  })

  it('desabilita o botão enquanto envia', async () => {
    let concluir: (r: Response) => void = () => {}
    fetchMock.mockReturnValue(new Promise<Response>((r) => (concluir = r)))
    renderizar('/login')

    await preencherEEnviar()

    expect(await screen.findByRole('button', { name: 'Entrando…' })).toBeDisabled()
    concluir(resposta(401, { detail: 'E-mail ou senha inválidos.' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Entrar' })).toBeEnabled())
  })

  it('mostra erros de validação (422) como texto legível', async () => {
    fetchMock.mockResolvedValue(
      resposta(422, { detail: [{ loc: ['body', 'email'], msg: 'E-mail inválido', type: 'x' }] }),
    )
    renderizar('/login')

    await preencherEEnviar()

    expect(await screen.findByText('E-mail inválido')).toBeInTheDocument()
  })

  it('mostra mensagem quando a rede falha no login', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    renderizar('/login')

    await preencherEEnviar()

    expect(await screen.findByText('Não foi possível conectar ao servidor.')).toBeInTheDocument()
  })

  it('mostra mensagem na rota protegida quando a rede falha', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    renderizar('/')

    expect(await screen.findByText('Não foi possível conectar ao servidor.')).toBeInTheDocument()
  })

  it('sai: chama o logout e mostra o login', async () => {
    fetchMock.mockImplementation(async (url) =>
      String(url) === '/api/auth/logout' ? resposta(204) : respostaDaMesa(String(url)),
    )
    renderizar('/')

    const usuario = userEvent.setup()
    await usuario.click(await screen.findByRole('button', { name: 'Sair' }))

    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeInTheDocument()
    const chamadas = fetchMock.mock.calls.filter(([u]) => String(u) === '/api/auth/logout')
    expect(chamadas).toHaveLength(1)
    expect(chamadas[0][1]?.method).toBe('POST')
  })

  it('redireciona para /login quando a sessão não existe', async () => {
    fetchMock.mockResolvedValue(resposta(401, { detail: 'Não autenticado.' }))
    renderizar('/')

    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeInTheDocument()
  })
})
