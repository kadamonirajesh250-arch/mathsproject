import React, { useState } from 'react'
import {
  GraduationCap,
  LogIn,
  UserPlus,
  Eye,
  EyeOff,
  BookOpen,
  Search,
  Sparkles,
  CheckSquare,
} from 'lucide-react'
import { apiRequest, setStoredToken } from '../api/client'

export default function AuthScreen({ onAuthenticated, initialNotice = '' }) {
  const [mode, setMode] = useState('login') // login | register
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
          ? { username: username.trim(), name: name.trim(), email: email.trim(), password }
          : { username: username.trim(), password }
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
    <div className="auth-wrapper" style={{ padding: '24px 16px' }}>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
          gap: 20,
          width: '100%',
          maxWidth: 940,
          alignItems: 'stretch',
        }}
      >
        {/* Before-You-Use Guide Panel */}
        <div
          className="auth-card"
          style={{
            maxWidth: '100%',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            gap: 16,
          }}
        >
          <div>
            <span className="badge badge-primary" style={{ marginBottom: 10 }}>
              Before You Start • Platform Overview
            </span>
            <h2 style={{ fontSize: '1.35rem', marginBottom: 8 }}>
              Smart AI Study Workspace Across Any Subject
            </h2>
            <p style={{ fontSize: '0.88rem', color: 'var(--text-muted)', marginTop: 0 }}>
              Store notes or PDFs once across any subject, build adaptive concept notebooks, find Google PDF links instantly, and master weak topics.
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 14 }}>
              <div style={{ padding: 11, borderRadius: 10, background: 'var(--primary-soft)', border: '1px solid rgba(79,70,229,0.2)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.88rem', color: 'var(--primary)' }}>
                  <BookOpen size={15} /> Adaptive Concept Notebooks &amp; Notes Studio
                </div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 3 }}>
                  Create personalized <strong>Concept Notebooks</strong> (adjust Real-World Examples vs. Theory depth), upload/update PDFs, and search Google PDF download links directly inside Quizzes &amp; Flashcards.
                </div>
              </div>

              <div style={{ padding: 11, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: '0.88rem' }}>
                  <CheckSquare size={15} color="var(--accent)" /> Quizzes, History &amp; Study Planner
                </div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 3 }}>
                  Attempt multi-document quizzes, review past answers in <strong>Quiz History</strong>, practice spaced-repetition flashcards, and export Power BI analytics.
                </div>
              </div>
            </div>
          </div>

          <div style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', fontSize: '0.8rem' }}>
            <strong style={{ display: 'block', marginBottom: 6 }}>Quick 3-Step Guide</strong>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5, color: 'var(--text-muted)' }}>
              <span><Sparkles size={12} style={{ verticalAlign: 'middle', marginRight: 5 }} />1. Click <strong>Create Account</strong> (new users) or <strong>Sign In</strong> with your username and password.</span>
              <span><Search size={12} style={{ verticalAlign: 'middle', marginRight: 5 }} />2. Upload a PDF, search Google PDFs, or load starter sample notes from the Dashboard.</span>
              <span><CheckSquare size={12} style={{ verticalAlign: 'middle', marginRight: 5 }} />3. Practice adaptive quizzes, build Concept Notebooks, and track weak topics.</span>
            </div>
          </div>
        </div>

        <div className="auth-card" style={{ maxWidth: '100%' }}>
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
    </div>
  )
}
