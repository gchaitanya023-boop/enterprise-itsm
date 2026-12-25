import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { AuthProvider } from './auth'
import Guard from './components/Guard'
import Layout from './components/Layout'
import Message from './components/Message'
import { adminOnly, staffOnly } from './menu'
import AuditPage from './pages/AuditPage'
import DashboardPage from './pages/DashboardPage'
import DepartmentsPage from './pages/DepartmentsPage'
import EditUserPage from './pages/EditUserPage'
import HomePage from './pages/HomePage'
import IncidentPage from './pages/IncidentPage'
import IncidentsPage from './pages/IncidentsPage'
import LoginPage from './pages/LoginPage'
import NewIncidentPage from './pages/NewIncidentPage'
import NewUserPage from './pages/NewUserPage'
import StatusPage from './pages/StatusPage'
import TeamsPage from './pages/TeamsPage'
import UsersPage from './pages/UsersPage'

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<Guard />}>
            <Route element={<Layout />}>
              <Route index element={<HomePage />} />
              <Route path="incidents" element={<IncidentsPage />} />
              <Route path="incidents/new" element={<NewIncidentPage />} />
              <Route path="incidents/:id" element={<IncidentPage />} />
              <Route element={<Guard roles={staffOnly} />}>
                <Route path="dashboard" element={<DashboardPage />} />
              </Route>
              <Route element={<Guard roles={adminOnly} />}>
                <Route path="users" element={<UsersPage />} />
                <Route path="users/new" element={<NewUserPage />} />
                <Route path="users/:id" element={<EditUserPage />} />
                <Route path="departments" element={<DepartmentsPage />} />
                <Route path="teams" element={<TeamsPage />} />
                <Route path="audit-log" element={<AuditPage />} />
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
