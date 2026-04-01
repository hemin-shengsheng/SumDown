import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Disclaimer } from './pages/Disclaimer'
import { Home } from './pages/Home'
import { Pricing } from './pages/Pricing'
import { Tool } from './pages/Tool'
import { ToolSummarize } from './pages/ToolSummarize'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="tool" element={<Tool />} />
          <Route path="tool/summarize" element={<ToolSummarize />} />
          <Route path="disclaimer" element={<Disclaimer />} />
          <Route path="pricing" element={<Pricing />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
