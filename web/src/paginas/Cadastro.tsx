import { Link, useNavigate } from 'react-router-dom'

import { useCadastro } from '@/api/auth'

import { FormularioAuth } from './FormularioAuth'

export function Cadastro() {
  const navegar = useNavigate()
  const cadastro = useCadastro()

  return (
    <FormularioAuth
      titulo="Criar conta"
      descricao="Use um e-mail e uma senha de pelo menos 8 caracteres."
      rotuloEnvio="Criar conta"
      rotuloEnviando="Criando conta…"
      autoCompleteSenha="new-password"
      erro={cadastro.error?.mensagem ?? null}
      enviando={cadastro.isPending}
      aoEnviar={(email, senha) =>
        cadastro.mutate({ email, senha }, { onSuccess: () => navegar('/') })
      }
      rodape={
        <>
          Já tem conta?{' '}
          <Link to="/login" className="underline">
            Entrar
          </Link>
        </>
      }
    />
  )
}
