import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api, statusOf } from './api'
import type { User } from './api'

type Session =
  | { state: 'loading' }
  | { state: 'offline' }
  | { state: 'ready'; user: User | null }

type Auth = {
  session: Session
  reload: () => Promise<void>
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  updateUser: (user: User) => void
}

const AuthContext = createContext<Auth | null>(null)
const signedOut: Session = { state: 'ready', user: null }

/** Remembers who is signed in and shares it with every page. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ state: 'loading' })

  const reload = useCallback(async () => {
    setSession({ state: 'loading' })
    try {
      const { data } = await api.get<User>('/auth/me')
      setSession({ state: 'ready', user: data })
    } catch (error) {
      setSession(statusOf(error) === 401 ? signedOut : { state: 'offline' })
    }
  }, [])

  useEffect(() => {
    // If the login expires while someone is working, send them to the login page.
    const id = api.interceptors.response.use(undefined, (error: unknown) => {
      if (statusOf(error) === 401) setSession(signedOut)
      return Promise.reject(error)
    })
    void reload()
    return () => api.interceptors.response.eject(id)
  }, [reload])

  async function login(email: string, password: string) {
    const { data } = await api.post<User>('/auth/login', { email, password })
    setSession({ state: 'ready', user: data })
  }

  async function logout() {
    await api.post('/auth/logout')
    setSession(signedOut)
  }

  // After you edit your own details, shows the new name straight away.
  const updateUser = (user: User) => setSession({ state: 'ready', user })

  return (
    <AuthContext.Provider value={{ session, reload, login, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside AuthProvider')
  return auth
}
