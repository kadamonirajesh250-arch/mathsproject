import React, { useState } from 'react'
import { GraduationCap, LogIn, UserPlus, Eye, EyeOff, BookOpen, Presentation } from 'lucide-react'
import { apiRequest, setStoredToken } from '../api/client'

export default function AuthScreen({ onAuthenticated, initialNotice = '' }) {
  const [mode, setMode] = useState('login') // login | register
  const [role, setRole] = useState('learner') // learner | educator
  const [username, setUsername] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(initialNotice)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setNotice('')
    if (mode === 'register' && password.length < 6) {
      setError('Password must be at least 6 characters long.')
      return
    }
    setLoading(true)
    try {
      const endpoint = mode === 'register' ? '/api/auth/register' : '/api/auth/login'
      const body =
        mode === 'register'
          ? { username: username.trim(), name: name.trim(), email: email.trim(), password, role }
          : { username: username.trim(), password, role }
      const data = await apiRequest(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      })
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
            <GraduationCap size={22} />
          </div>
          <div>
            <h1 style={{ fontSize: '1.4rem' }}>StudyBuddy</h1>
            <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)', display: 'block', lineHeight: 1.3 }}>
              Smart Student Learning and Academic Management System
            </span>
          </div>
        </div>

        <div className="tabs">
          <button
            type="button"
            className={`tab-btn ${mode === 'login' ? 'active' : ''}`}
            onClick={() => { setMode('login'); setError(''); setNotice('') }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === 'register' ? 'active' : ''}`}
            onClick={() => { setMode('register'); setError(''); setNotice('') }}
          >
            Create Account
          </button>
        </div>

        {notice && !error && <div className="alert alert-warning">{notice}</div>}
        {error && <div className="alert alert-danger">{error}</div>}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
          <div>
            <label className="field-label">Are you a Learner or an Educator?</label>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <button
                type="button"
                onClick={() => setRole('learner')}
                style={{
                  padding: '10px 10px',
                  borderRadius: 10,
                  border: `1.5px solid ${role === 'learner' ? 'var(--primary)' : 'var(--border)'}`,
                  background: role === 'learner' ? 'var(--primary-soft)' : 'var(--surface-alt)',
                  textAlign: 'left',
                  cursor: 'pointer',
                  color: 'inherit',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.88rem', color: role === 'learner' ? 'var(--primary)' : 'inherit' }}>
                  <BookOpen size={15} /> Learner
                </div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: 2 }}>
                  Concept Notebooks, PDF search &amp; Quizzes
                </div>
              </button>
              <button
                type="button"
                onClick={() => setRole('educator')}
                style={{
                  padding: '10px 10px',
                  borderRadius: 10,
                  border: `1.5px solid ${role === 'educator' ? 'var(--primary)' : 'var(--border)'}`,
                  background: role === 'educator' ? 'var(--primary-soft)' : 'var(--surface-alt)',
                  textAlign: 'left',
                  cursor: 'pointer',
                  color: 'inherit',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.88rem', color: role === 'educator' ? 'var(--primary)' : 'inherit' }}>
                  <Presentation size={15} /> Educator
                </div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: 2 }}>
                  All Learner tools + Conduct Class Quiz
                </div>
              </button>
            </div>
          </div>

          <div>
            <label className="field-label">Username</label>
            <input
              className="input"
              placeholder="Enter username"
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
                  placeholder="Enter your full name"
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
                  placeholder="student@university.edu"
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
            {mode === 'register' ? <UserPlus size={17} /> : <LogIn size={17} />}
            {loading ? 'Signing in...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>
      </div>
    </div>
  )
}
