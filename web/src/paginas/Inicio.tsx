import { useEu, useLogout } from '@/api/auth'
import { Button } from '@/components/ui/button'

// Placeholder: a Mesa de trabalho entra na Task 18.
export function Inicio() {
  const eu = useEu()
  const logout = useLogout()
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-4">
      <h1 className="text-xl font-semibold">Fundamenta</h1>
      <p className="text-sm text-muted-foreground">Conectado como {eu.data?.email}</p>
      <Button variant="outline" disabled={logout.isPending} onClick={() => logout.mutate()}>
        Sair
      </Button>
    </main>
  )
}
