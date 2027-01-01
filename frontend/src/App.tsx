import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { Home } from '@/pages/Home'

/** TODO(C): /admin/... lives in pages/admin, /bank/... in pages/bank. */
export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="*" element={<Home />} />
      </Routes>
    </BrowserRouter>
  )
}
