import { describe, expect, it } from 'vitest'

import type { CitacaoVerificada, Selo } from '@/api/tipos'

import { resumoCitacoes } from './citacoes'
import { formatarUsd } from './formato'

function citacoes(...selos: Selo[]): CitacaoVerificada[] {
  return selos.map((selo, i) => ({ rotulo: `C${i}`, selo, trecho_id: i, origem: 'id' }))
}

describe('resumoCitacoes', () => {
  it('escreve cada selo por extenso, no singular ou no plural', () => {
    expect(resumoCitacoes(citacoes('verificada', 'revogada'))).toBe(
      '2 citações · 1 verificada · 1 revogada',
    )
    expect(
      resumoCitacoes(
        citacoes(
          'verificada',
          'verificada',
          'revogada',
          'revogada',
          'fora_do_acervo',
          'fora_do_acervo',
          'nao_fundamentada',
          'nao_fundamentada',
        ),
      ),
    ).toBe('8 citações · 2 verificadas · 2 revogadas · 2 fora do acervo · 2 não fundamentadas')
    expect(resumoCitacoes(citacoes('fora_do_acervo', 'nao_fundamentada'))).toBe(
      '2 citações · 1 fora do acervo · 1 não fundamentada',
    )
    expect(resumoCitacoes(citacoes('verificada'))).toBe('1 citação · 1 verificada')
    expect(resumoCitacoes([])).toBe('0 citações')
  })
})

describe('formatarUsd', () => {
  it('valor inválido vira "n/d", sem travessão', () => {
    expect(formatarUsd('abc')).toBe('n/d')
  })
})
