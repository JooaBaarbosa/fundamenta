import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { Selo } from '@/api/tipos'

import { SeloCitacao } from './SeloCitacao'

describe('SeloCitacao', () => {
  it.each<[Selo, string, string]>([
    ['verificada', '✓ CLT, art. 391', 'Citação verificada: CLT, art. 391'],
    ['revogada', '⚠ revogada: CLT, art. 391', 'Citação revogada: CLT, art. 391'],
    ['fora_do_acervo', '? fora do acervo: CLT, art. 391', 'Citação fora do acervo: CLT, art. 391'],
    [
      'nao_fundamentada',
      '✗ não fundamentada: CLT, art. 391',
      'Citação não fundamentada: CLT, art. 391',
    ],
  ])('o selo %s mostra o rótulo e o aria-label', (selo, texto, aria) => {
    render(<SeloCitacao selo={selo} rotulo="CLT, art. 391" />)

    expect(screen.getByLabelText(aria)).toHaveTextContent(texto)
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
