import { Navigate, Route, Routes } from 'react-router-dom'

import { Toaster } from '@/components/ui/sonner'

import { Cadastro } from './paginas/Cadastro'
import { Login } from './paginas/Login'
import { Mesa } from './paginas/Mesa'
import { RotaProtegida } from './paginas/RotaProtegida'

export default function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/cadastro" element={<Cadastro />} />
        <Route element={<RotaProtegida />}>
          <Route path="/" element={<Mesa />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <Toaster />
    </>
  )
}
