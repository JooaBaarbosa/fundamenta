import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ErroApi, requisitar } from './cliente'
import type { Credenciais, Usuario } from './tipos'

export const CHAVE_EU = ['eu'] as const

export function useEu() {
  return useQuery<Usuario, ErroApi>({
    queryKey: CHAVE_EU,
    queryFn: () => requisitar<Usuario>('/auth/eu'),
    retry: false,
    staleTime: 60_000,
  })
}

function useEntrada(caminho: '/auth/login' | '/auth/registrar') {
  const cliente = useQueryClient()
  return useMutation<Usuario, ErroApi, Credenciais>({
    mutationFn: (dados) =>
      requisitar<Usuario>(caminho, { method: 'POST', body: JSON.stringify(dados) }),
    onSuccess: (usuario) => cliente.setQueryData(CHAVE_EU, usuario),
  })
}

export const useLogin = () => useEntrada('/auth/login')
export const useCadastro = () => useEntrada('/auth/registrar')

export function useLogout() {
  const cliente = useQueryClient()
  return useMutation<void, ErroApi, void>({
    mutationFn: () => requisitar<void>('/auth/logout', { method: 'POST' }),
    onSuccess: () => {
      cliente.clear()
    },
  })
}
