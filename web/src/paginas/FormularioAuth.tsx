import { ScaleIcon } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'

import { Rodape } from '@/components/Rodape'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface Props {
  titulo: string
  descricao: string
  rotuloEnvio: string
  rotuloEnviando: string
  erro: string | null
  enviando: boolean
  aoEnviar: (email: string, senha: string) => void
  rodape: ReactNode
  autoCompleteSenha: 'current-password' | 'new-password'
}

export function FormularioAuth(p: Props) {
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')

  function enviar(e: FormEvent) {
    e.preventDefault()
    p.aoEnviar(email, senha)
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <main className="flex flex-1 flex-col items-center justify-center gap-6 p-4">
        <header className="flex max-w-sm flex-col items-center gap-1.5 text-center">
          <p className="flex items-center gap-2 font-serif text-2xl font-semibold text-primary">
            <ScaleIcon aria-hidden="true" className="size-6" />
            Fundamenta
          </p>
          <p className="text-sm text-muted-foreground">
            Assistente de pesquisa jurídica com citações verificadas, para advogados.
          </p>
        </header>
        <Card className="w-full max-w-sm">
          <CardHeader>
            <CardTitle>{p.titulo}</CardTitle>
            <CardDescription>{p.descricao}</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={enviar} className="flex flex-col gap-4">
              <div className="flex flex-col gap-2">
                <Label htmlFor="email">E-mail</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="senha">Senha</Label>
                <Input
                  id="senha"
                  type="password"
                  autoComplete={p.autoCompleteSenha}
                  required
                  minLength={8}
                  value={senha}
                  onChange={(e) => setSenha(e.target.value)}
                />
              </div>
              {p.erro && (
                <p role="alert" className="text-sm text-destructive">
                  {p.erro}
                </p>
              )}
              <Button type="submit" disabled={p.enviando}>
                {p.enviando ? p.rotuloEnviando : p.rotuloEnvio}
              </Button>
              <p className="text-center text-sm text-muted-foreground">{p.rodape}</p>
            </form>
          </CardContent>
        </Card>
      </main>
      <Rodape />
    </div>
  )
}
