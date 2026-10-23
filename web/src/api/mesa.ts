// Consultas e mutações da mesa de trabalho (casos, mensagens, acervo e uso).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ErroApi, requisitar } from './cliente'
import type { Caso, Mensagem, ResumoUso, TrechoComAviso, Vizinhos } from './tipos'

export const chaves = {
  casos: ['casos'] as const,
  listaCasos: (q: string, arquivados: boolean) => ['casos', { q, arquivados }] as const,
  mensagens: (casoId: number) => ['mensagens', casoId] as const,
  uso: ['uso'] as const,
  trecho: (id: number) => ['trecho', id] as const,
  vizinhos: (id: number) => ['vizinhos', id] as const,
}

export function useCasos(q: string, arquivados: boolean) {
  return useQuery<Caso[], ErroApi>({
    queryKey: chaves.listaCasos(q, arquivados),
    queryFn: () => {
      const params = new URLSearchParams({ arquivados: String(arquivados) })
      if (q) params.set('q', q)
      return requisitar<Caso[]>(`/casos?${params}`)
    },
    placeholderData: (anterior) => anterior,
  })
}

export function useCriarCaso() {
  const cliente = useQueryClient()
  return useMutation<Caso, ErroApi, string>({
    mutationFn: (titulo) =>
      requisitar<Caso>('/casos', { method: 'POST', body: JSON.stringify({ titulo }) }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.casos }),
  })
}

export function useAtualizarCaso() {
  const cliente = useQueryClient()
  return useMutation<Caso, ErroApi, { id: number; titulo?: string; arquivado?: boolean }>({
    mutationFn: ({ id, ...dados }) =>
      requisitar<Caso>(`/casos/${id}`, { method: 'PATCH', body: JSON.stringify(dados) }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.casos }),
  })
}

export function useExcluirCaso() {
  const cliente = useQueryClient()
  return useMutation<void, ErroApi, number>({
    mutationFn: (id) => requisitar<void>(`/casos/${id}`, { method: 'DELETE' }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.casos }),
  })
}

export function useMensagens(casoId: number | null) {
  return useQuery<Mensagem[], ErroApi>({
    queryKey: chaves.mensagens(casoId ?? 0),
    queryFn: () => requisitar<Mensagem[]>(`/casos/${casoId}/mensagens`),
    enabled: casoId !== null,
  })
}

export function useUso() {
  return useQuery<ResumoUso, ErroApi>({
    queryKey: chaves.uso,
    queryFn: () => requisitar<ResumoUso>('/uso'),
  })
}

export function useTrecho(id: number | null) {
  return useQuery<TrechoComAviso, ErroApi>({
    queryKey: chaves.trecho(id ?? 0),
    queryFn: () => requisitar<TrechoComAviso>(`/acervo/trechos/${id}`),
    enabled: id !== null,
    staleTime: Infinity,
  })
}

export function useVizinhos(id: number | null) {
  return useQuery<Vizinhos, ErroApi>({
    queryKey: chaves.vizinhos(id ?? 0),
    queryFn: () => requisitar<Vizinhos>(`/acervo/trechos/${id}/vizinhos`),
    enabled: id !== null,
    staleTime: Infinity,
  })
}
