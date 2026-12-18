import React, { useEffect, useState } from 'react'
import { GraduationCap, LogIn, UserPlus, ShieldCheck, Eye, EyeOff } from 'lucide-react'
import { apiRequest, setStoredToken } from '../api/client'

export default function AuthScreen({ onAuthenticated, isAdminPortal = false }) {
  const [mode, setMode] = useState(isAdminPortal ? 'admin' : 'login') // login | register | admin
  const [username, setUsername] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (isAdminPortal) {
      setMode('admin')
    }
  }, [isAdminPortal])

  const isAdminMode = mode === 'admin'

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (mode === 'register' && password.length < 6) {
      setError('Password must be at least 6 characters long.')
      return
    }
    setLoading(true)
    try {
      const endpoint = mode === 'register' ? '/api/auth/register' : '/api/auth/login'
      const body =
        mode === 'register'
          ? { username: username.trim(), name: name.trim(), email: email.trim(), password }
          : { username: username.trim(), password }
      const data = await apiRequest(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      })
      if (isAdminMode && data.user?.role !== 'admin') {
        setError('Access denied: Administrator account required.')
        return
      }
      setStoredToken(data.token)
      onAuthenticated(data.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleDemoStudentLogin = async () => {
    setError('')
    setLoading(true)
    try {
      const data = await apiRequest('/api/auth/demo-login', { method: 'POST' })
      setStoredToken(data.token)
      onAuthenticated(data.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
          <div className="brand-icon">
            {isAdminMode ? <ShieldCheck size={22} /> : <GraduationCap size={22} />}
          </div>
          <div>
            <h1 style={{ fontSize: '1.4rem' }}>{isAdminMode ? 'Study Buddy Admin' : 'Study Buddy'}</h1>
            <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              {isAdminMode ? 'Protected Administrator Portal' : 'AI-Powered Personal Study Assistant'}
            </span>
          </div>
        </div>

        <div className="tabs">
          <button
            type="button"
            className={`tab-btn ${mode === 'login' ? 'active' : ''}`}
            onClick={() => { setMode('login'); setError('') }}
          >
            Student Sign In
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === 'register' ? 'active' : ''}`}
            onClick={() => { setMode('register'); setError('') }}
          >
            Create Account
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === 'admin' ? 'active' : ''}`}
            onClick={() => { setMode('admin'); setError('') }}
          >
            <ShieldCheck size={14} style={{ verticalAlign: 'middle', marginRight: 4 }} />
            Admin Login
          </button>
        </div>

        {error && <div className="alert alert-danger">{error}</div>}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
          <div>
            <label className="field-label">Username</label>
            <input
              className="input"
              placeholder={isAdminMode ? 'Enter administrator username' : 'Enter username'}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
            />
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="field-label">Full Name</label>
                <input
                  className="input"
                  placeholder="Alex Student"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="field-label">Email (optional)</label>
                <input
                  className="input"
                  type="email"
                  placeholder="alex@university.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </>
          )}

          <div>
            <label className="field-label">
              Password {mode === 'register' && <span style={{ fontWeight: 400 }}>(min. 6 characters)</span>}
            </label>
            <div className="input-password-wrap">
              <input
                className="input"
                type={showPassword ? 'text' : 'password'}
                placeholder="Enter password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                required
              />
              <button
                type="button"
                className="input-eye-btn"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <button className="btn btn-primary" type="submit" disabled={loading}>
            {mode === 'register' ? <UserPlus size={17} /> : isAdminMode ? <ShieldCheck size={17} /> : <LogIn size={17} />}
            {loading ? 'Signing in...' : isAdminMode ? 'Sign In to Admin Portal' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>

          {mode === 'login' && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleDemoStudentLogin}
              disabled={loading}
            >
              <GraduationCap size={16} /> Quick Demo Student Login
            </button>
          )}
        </form>
      </div>
    </div>
  )
}
