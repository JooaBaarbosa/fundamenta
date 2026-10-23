import { Navigate, Outlet } from 'react-router-dom'

import { useEu } from '@/api/auth'

export function RotaProtegida() {
  const eu = useEu()
  if (eu.isPending) {
    return <p className="p-6 text-sm text-muted-foreground">Carregando…</p>
  }
  if (eu.isError) {
    if (eu.error.status === 401) return <Navigate to="/login" replace />
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {eu.error.mensagem}
      </p>
    )
  }
  return <Outlet />
}
