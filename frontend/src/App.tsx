import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { AuthProvider } from './auth'
import Guard from './components/Guard'
import Layout from './components/Layout'
import Message from './components/Message'
import { adminOnly } from './menu'
import HomePage from './pages/HomePage'
import LoginPage from './pages/LoginPage'
import StatusPage from './pages/StatusPage'

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<Guard />}>
            <Route element={<Layout />}>
              <Route index element={<HomePage />} />
              <Route element={<Guard roles={adminOnly} />}>
                <Route path="system-status" element={<StatusPage />} />
              </Route>
              <Route
                path="*"
                element={
                  <Message title="Page not found">
                    <Link to="/" className="text-action underline">
                      Go to Home
                    </Link>
                  </Message>
                }
              />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
