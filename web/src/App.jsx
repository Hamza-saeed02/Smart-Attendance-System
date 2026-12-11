import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { ToastProvider } from './components/Toast'
import Dashboard from './pages/Dashboard'
import Mark from './pages/Mark'
import Review from './pages/Review'
import Students from './pages/Students'
import Sessions from './pages/Sessions'
import Liveness from './pages/Liveness'
import Results from './pages/Results'

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/mark" element={<Mark />} />
            <Route path="/review" element={<Review />} />
            <Route path="/students" element={<Students />} />
            <Route path="/sessions" element={<Sessions />} />
            <Route path="/liveness" element={<Liveness />} />
            <Route path="/results" element={<Results />} />
            <Route path="*" element={<Dashboard />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </ToastProvider>
  )
}
