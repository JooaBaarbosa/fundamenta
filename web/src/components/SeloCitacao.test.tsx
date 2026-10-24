import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { Selo } from '@/api/tipos'

import { SeloCitacao } from './SeloCitacao'

describe('SeloCitacao', () => {
  it.each<[Selo, string, string, string]>([
    ['verificada', 'CLT, art. 391', 'Citação verificada: CLT, art. 391', 'lucide-check'],
    [
      'revogada',
      'revogada: CLT, art. 391',
      'Citação revogada: CLT, art. 391',
      'lucide-triangle-alert',
    ],
    [
      'fora_do_acervo',
      'fora do acervo: CLT, art. 391',
      'Citação fora do acervo: CLT, art. 391',
      'lucide-circle-question-mark',
    ],
    [
      'nao_fundamentada',
      'não fundamentada: CLT, art. 391',
      'Citação não fundamentada: CLT, art. 391',
      'lucide-x',
    ],
  ])('o selo %s mostra ícone SVG, o rótulo e o aria-label', (selo, texto, aria, icone) => {
    render(<SeloCitacao selo={selo} rotulo="CLT, art. 391" />)

    const selado = screen.getByLabelText(aria)
    expect(selado).toHaveTextContent(new RegExp(`^${texto}$`))
    const svg = selado.querySelector('svg')
    expect(svg).toHaveAttribute('aria-hidden', 'true')
    expect(svg).toHaveClass(icone)
  })

  it('o selo não tem formato de pílula', () => {
    render(<SeloCitacao selo="verificada" rotulo="Art. 1º" />)

    const selado = screen.getByLabelText('Citação verificada: Art. 1º')
    expect(selado).not.toHaveClass('rounded-full')
    expect(selado).toHaveClass('rounded-md')
  })

  it('o pulso do selo pendente respeita a redução de movimento', () => {
    render(<SeloCitacao selo={null} rotulo="T1" />)

    const selado = screen.getByLabelText('Citação T1, verificação pendente')
    expect(selado).toHaveClass('motion-safe:animate-pulse')
    expect(selado).not.toHaveClass('animate-pulse')
  })

  it('os quatro selos usam cores distintas', () => {
    const selos: Selo[] = ['verificada', 'revogada', 'fora_do_acervo', 'nao_fundamentada']
    const { container } = render(
      <>
        {selos.map((s) => (
          <SeloCitacao key={s} selo={s} rotulo="Art. 1º" />
        ))}
      </>,
    )

    const classes = selos.map((s) => container.querySelector(`[data-selo="${s}"]`)!.className)
    expect(new Set(classes).size).toBe(4)
  })

  it('sem relatório fica neutro e, com onClick, é um botão', async () => {
    const aoClicar = vi.fn()
    render(<SeloCitacao selo={null} rotulo="T12" onClick={aoClicar} />)

    const botao = screen.getByRole('button', { name: 'Citação T12, verificação pendente' })
    await userEvent.setup().click(botao)
    expect(aoClicar).toHaveBeenCalledOnce()
  })
})
