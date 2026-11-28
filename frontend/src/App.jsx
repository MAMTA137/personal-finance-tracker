import { useState, useEffect } from 'react'
import Login from './components/Login'
import Register from './components/Register'
import Dashboard from './components/Dashboard'
import './App.css'
import { API_BASE_URL } from './config'

function App() {
  // Everyone starts on the dashboard; signing in is optional (needed to save history).
  const [currentView, setCurrentView] = useState('dashboard')
  const [user, setUser] = useState(null)
  const storedToken = localStorage.getItem('access_token')
  const validToken = storedToken && storedToken !== 'null' && storedToken !== 'undefined' ? storedToken : null
  // Only show "Loading..." while a saved login is being checked.
  const [loading, setLoading] = useState(Boolean(validToken))

  useEffect(() => {
    // Check if user is logged in on app start
    if (!validToken) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      return
    }

    const verifyToken = async (token) => {
      try {
        const response = await fetch(`${API_BASE_URL}/api/auth/profile`, {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        })

        if (response.ok) {
          const data = await response.json()
          setUser(data.user)
          setCurrentView('dashboard')
        } else {
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
        }
      } catch (error) {
        console.error('Token verification failed:', error)
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
      }
      setLoading(false)
    }

    // Verify token with backend
    verifyToken(validToken)
  }, [validToken])

  const handleLogin = (userData, tokens) => {
    const accessToken = tokens?.access_token
    const refreshToken = tokens?.refresh_token
    const validToken = accessToken && accessToken !== 'null' && accessToken !== 'undefined' ? accessToken : null

    if (!validToken) {
      console.error('Invalid access token received during login')
      return
    }

    setUser(userData)
    localStorage.setItem('access_token', validToken)
    localStorage.setItem('refresh_token', refreshToken ?? '')
    setCurrentView('dashboard')
  }

  const handleLogout = () => {
    setUser(null)
    localStorage.removeItem('access_token')
    localStorage.removeItem('refresh_token')
    setCurrentView('dashboard')
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="text-slate-900 text-xl">Loading...</div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {currentView === 'login' && (
        <Login
          onSwitchToRegister={() => setCurrentView('register')}
          onLogin={handleLogin}
          onCancel={() => setCurrentView('dashboard')}
        />
      )}
      {currentView === 'register' && (
        <Register
          onSwitchToLogin={() => setCurrentView('login')}
          onRegister={handleLogin}
          onCancel={() => setCurrentView('dashboard')}
        />
      )}
      {currentView === 'dashboard' && (
        <Dashboard
          user={user}
          token={user ? validToken : null}
          onLogout={handleLogout}
          onSignIn={() => setCurrentView('login')}
          onSignUp={() => setCurrentView('register')}
        />
      )}
    </div>
  )
}

export default App
