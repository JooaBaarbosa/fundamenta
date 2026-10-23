import { Navigate, Route, Routes } from 'react-router-dom'

import { Toaster } from '@/components/ui/sonner'

import { Cadastro } from './paginas/Cadastro'
import { Inicio } from './paginas/Inicio'
import { Login } from './paginas/Login'
import { RotaProtegida } from './paginas/RotaProtegida'

export default function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/cadastro" element={<Cadastro />} />
        <Route element={<RotaProtegida />}>
          <Route path="/" element={<Inicio />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <Toaster />
    </>
  )
}
