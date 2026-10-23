import { Link, useNavigate } from 'react-router-dom'

import { useLogin } from '@/api/auth'

import { FormularioAuth } from './FormularioAuth'

export function Login() {
  const navegar = useNavigate()
  const login = useLogin()

  return (
    <FormularioAuth
      titulo="Entrar no Fundamenta"
      descricao="Acesse sua conta para continuar."
      rotuloEnvio="Entrar"
      rotuloEnviando="Entrando…"
      autoCompleteSenha="current-password"
      erro={login.error?.mensagem ?? null}
      enviando={login.isPending}
      aoEnviar={(email, senha) =>
        login.mutate({ email, senha }, { onSuccess: () => navegar('/') })
      }
      rodape={
        <>
          Não tem conta?{' '}
          <Link to="/cadastro" className="underline">
            Cadastre-se
          </Link>
        </>
      }
    />
  )
}
