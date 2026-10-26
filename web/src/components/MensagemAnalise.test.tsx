import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { Analise, CitacaoVerificada } from '@/api/tipos'

import { MensagemAnalise } from './MensagemAnalise'

const analise: Analise = {
  fatos_relevantes: ['Dispensa no 80º dia do contrato de experiência.'],
  questoes_juridicas: [
    {
      questao: 'Há estabilidade no contrato de experiência?',
      fundamentos: [{ afirmacao: 'A garantia independe da modalidade.', citacoes: ['T1'] }],
      jurisprudencia: [{ tese: 'Súmula aplicável ao contrato a termo.', citacoes: ['T2'] }],
    },
  ],
  teses_possiveis: ['Reintegração ou indenização substitutiva.'],
  riscos_e_contrapontos: [],
  informacoes_faltantes: ['Data provável da concepção.'],
  proximos_passos: ['Juntar o exame de ultrassom.'],
}

const citacoes: CitacaoVerificada[] = [
  { rotulo: 'ADCT, art. 10', selo: 'verificada', trecho_id: 1, origem: 'id' },
  { rotulo: 'CLT, art. 391-A', selo: 'revogada', trecho_id: 2, origem: 'id' },
]

describe('MensagemAnalise', () => {
  it('mostra as seções, o resumo das citações e abre a fonte do selo', async () => {
    const aoAbrirFonte = vi.fn()
    render(
      <MensagemAnalise
        analise={analise}
        markdown="## Fatos relevantes"
        citacoes={citacoes}
        aoAbrirFonte={aoAbrirFonte}
      />,
    )

    expect(screen.getByText(/Questão 1/)).toBeInTheDocument()
    expect(screen.getByText('Há estabilidade no contrato de experiência?')).toBeInTheDocument()
    expect(screen.getByText('2 citações · 1 verificada · 1 revogada')).toBeInTheDocument()

    await userEvent
      .setup()
      .click(screen.getByRole('button', { name: 'Citação revogada: CLT, art. 391-A' }))
    expect(aoAbrirFonte).toHaveBeenCalledWith(2)
  })

  it('sem relatório os selos ficam neutros', () => {
    render(
      <MensagemAnalise analise={analise} markdown="" citacoes={null} aoAbrirFonte={() => {}} />,
    )

    expect(
      screen.getByRole('button', { name: 'Citação T1, verificação pendente' }),
    ).toBeInTheDocument()
  })

  it('copia o markdown da análise', async () => {
    const usuario = userEvent.setup()
    const escrever = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
    render(
      <MensagemAnalise
        analise={analise}
        markdown="## Fatos relevantes"
        citacoes={null}
        aoAbrirFonte={() => {}}
      />,
    )

    await usuario.click(screen.getByRole('button', { name: /Copiar análise \(\.md\)/ }))
    expect(escrever).toHaveBeenCalledWith('## Fatos relevantes')
  })
})
