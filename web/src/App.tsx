import { Navigate, Route, Routes } from 'react-router-dom'

import { Toaster } from '@/components/ui/sonner'

import { Cadastro } from './paginas/Cadastro'
import { Login } from './paginas/Login'
import { Mesa } from './paginas/Mesa'
import { Privacidade } from './paginas/Privacidade'
import { RotaProtegida } from './paginas/RotaProtegida'
import { Termos } from './paginas/Termos'

export default function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/cadastro" element={<Cadastro />} />
        <Route path="/privacidade" element={<Privacidade />} />
        <Route path="/termos" element={<Termos />} />
        <Route element={<RotaProtegida />}>
          <Route path="/" element={<Mesa />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <Toaster />
    </>
  )
}
