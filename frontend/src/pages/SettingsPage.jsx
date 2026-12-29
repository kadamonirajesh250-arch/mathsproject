import React, { useEffect, useState } from 'react'
import { Settings, Key, CheckCircle2, Database, Sparkles, Sun, Moon, LogOut, Lock, Eye, EyeOff } from 'lucide-react'
import { apiRequest, setStoredToken } from '../api/client'

export default function SettingsPage({ user, onUserUpdated, theme, onToggleTheme, onLogout, onNavigate }) {
  const [name, setName] = useState(user?.name || '')
  const [email, setEmail] = useState(user?.email || '')
  const [dailyGoal, setDailyGoal] = useState(user?.daily_study_goal_hours || 2.5)
  const [geminiKey, setGeminiKey] = useState('')
  const [testResult, setTestResult] = useState(null)
  const [testingGemini, setTestingGemini] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setName(user?.name || '')
    setEmail(user?.email || '')
    setDailyGoal(user?.daily_study_goal_hours || 2.5)
  }, [user?.id, user?.name, user?.email, user?.daily_study_goal_hours])

  // Password change state
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [changingPassword, setChangingPassword] = useState(false)

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMessage({ type: '', text: '' })
    try {
      const payload = {
        name,
        email,
        daily_study_goal_hours: Number(dailyGoal),
        preferred_theme: theme,
      }
      if (geminiKey.trim()) {
        payload.gemini_api_key = geminiKey.trim()
      }
      const res = await apiRequest('/api/auth/settings', {
        method: 'PUT',
        body: JSON.stringify(payload),
      })
      if (res.token) setStoredToken(res.token)
      onUserUpdated(res.user)
      setGeminiKey('')
      setMessage({ type: 'success', text: 'Profile and preferences saved!' })
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setSaving(false)
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    setMessage({ type: '', text: '' })
    if (newPassword.length < 6) {
      setMessage({ type: 'danger', text: 'New password must be at least 6 characters long.' })
      return
    }
    if (newPassword !== confirmPassword) {
      setMessage({ type: 'danger', text: 'New password and confirmation do not match.' })
      return
    }
    setChangingPassword(true)
    try {
      const res = await apiRequest('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      })
      if (res.token) setStoredToken(res.token)
      if (res.user) onUserUpdated(res.user)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setMessage({ type: 'success', text: 'Password updated successfully!' })
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setChangingPassword(false)
    }
  }

  const handleTestGemini = async () => {
    setTestResult(null)
    setTestingGemini(true)
    try {
      const res = await apiRequest('/api/auth/test-gemini', {
        method: 'POST',
        body: JSON.stringify({ api_key: geminiKey.trim() || null }),
      })
      setTestResult(res)
    } catch (err) {
      setTestResult({ connected: false, message: err.message })
    } finally {
      setTestingGemini(false)
    }
  }

  const handleClearGeminiKey = async () => {
    setSaving(true)
    setMessage({ type: '', text: '' })
    setTestResult(null)
    try {
      const res = await apiRequest('/api/auth/settings', {
        method: 'PUT',
        body: JSON.stringify({ clear_gemini_key: true }),
      })
      if (res.token) setStoredToken(res.token)
      onUserUpdated(res.user)
      setGeminiKey('')
      setMessage({ type: 'info', text: 'Custom Gemini API key cleared.' })
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setSaving(false)
    }
  }

  const handleLoadDemo = async (withAnalytics) => {
    try {
      await apiRequest(`/api/auth/load-samples?include_demo_analytics=${withAnalytics}`, { method: 'POST' })
      setMessage({
        type: 'success',
        text: withAnalytics
          ? 'Multi-subject sample notes and demo quiz/topic mastery analytics loaded!'
          : 'Sample multi-subject study notes loaded into Stored Notes.',
      })
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Settings size={18} color="var(--primary)" /> {user?.role === 'admin' ? 'Administrator Profile & Preferences' : 'Student Profile & Preferences'}
            </h3>
          </div>
          <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
            <div>
              <label className="field-label">Username</label>
              <input className="input" value={user?.username || ''} disabled />
            </div>
            <div>
              <label className="field-label">Full Name</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div>
              <label className="field-label">Email</label>
              <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="field-label">Daily Goal (Hours)</label>
              <input className="input" type="number" step="0.5" min="0.5" max="12" value={dailyGoal} onChange={(e) => setDailyGoal(e.target.value)} />
            </div>
            <div>
              <label className="field-label">Google Gemini API Key (Optional Override)</label>
              <input
                className="input"
                type="password"
                placeholder={user?.gemini_configured ? 'Gemini API key is configured (enter new key to update)' : 'Paste your Gemini API key from Google AI Studio'}
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <button className="btn btn-primary" type="submit" disabled={saving}>
                <CheckCircle2 size={15} /> {saving ? 'Saving...' : 'Save Settings'}
              </button>
              {user?.has_custom_gemini_key && (
                <button type="button" className="btn btn-danger btn-sm" onClick={handleClearGeminiKey} disabled={saving}>
                  Clear Saved Key
                </button>
              )}
              <button type="button" className="btn btn-secondary" onClick={onToggleTheme}>
                {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
                Switch to {theme === 'light' ? 'Dark' : 'Light'} Mode
              </button>
            </div>
          </form>

          <hr style={{ border: 'none', borderTop: '1px solid var(--border)', margin: '20px 0' }} />

          <div className="card-header" style={{ marginBottom: 12 }}>
            <h4 className="card-title" style={{ fontSize: '0.98rem' }}>
              <Lock size={16} color="var(--primary)" /> Change Account Password
            </h4>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setShowPasswords((p) => !p)}
            >
              {showPasswords ? <EyeOff size={14} /> : <Eye size={14} />}
              {showPasswords ? 'Hide' : 'Show'}
            </button>
          </div>
          <form onSubmit={handleChangePassword} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              className="input"
              type={showPasswords ? 'text' : 'password'}
              placeholder="Current password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
            />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <input
                className="input"
                type={showPasswords ? 'text' : 'password'}
                placeholder="New password (min 6 chars)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
              <input
                className="input"
                type={showPasswords ? 'text' : 'password'}
                placeholder="Confirm new password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </div>
            <button className="btn btn-secondary" type="submit" disabled={changingPassword}>
              <Lock size={15} /> {changingPassword ? 'Updating Password...' : 'Update Password'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Key size={18} color="var(--accent)" /> AI Connection, Sample Data &amp; Analytics
            </h3>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <strong>Google Gemini API Status</strong>
                <span className={`badge ${user?.gemini_configured ? 'badge-success' : 'badge-warning'}`}>
                  {user?.gemini_configured
                    ? `Configured (${user.gemini_model}${user.gemini_key_source === 'custom' ? ' • Custom Key' : ' • .env'})`
                    : 'Offline Note Mode Active'}
                </span>
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: 0 }}>
                Add <code>GEMINI_API_KEY</code> in <code>.env</code> or paste it on the left for Gemini AI synthesis. Without a key, Offline Note Mode still works for summaries, Q&amp;A, quizzes, flashcards, and planning.
              </p>
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleTestGemini} disabled={testingGemini}>
                {testingGemini ? 'Testing...' : 'Test Gemini Connection'}
              </button>
              {testResult && (
                <div className={`alert ${testResult.connected ? 'alert-success' : 'alert-warning'}`} style={{ marginTop: 10, marginBottom: 0 }}>
                  {testResult.message}
                </div>
              )}
            </div>

            {user?.role === 'admin' ? (
              <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <strong>Administrator Workspace</strong>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Manage student accounts, quiz marks, and PDFs</div>
                </div>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => onNavigate('admin')}>
                  Open Admin Dashboard
                </button>
              </div>
            ) : (
              <>
                <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <strong style={{ display: 'block', marginBottom: 6 }}>Sample Data &amp; Demo Mode</strong>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleLoadDemo(false)}>
                      <Sparkles size={14} /> Load Sample Multi-Subject Notes
                    </button>
                    <button type="button" className="btn btn-primary btn-sm" onClick={() => handleLoadDemo(true)}>
                      <Database size={14} /> Load Demo Progress &amp; Weak Topics
                    </button>
                  </div>
                </div>

                <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <strong>Power BI CSV Exports</strong>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Download all 5 CSV datasets &amp; README</div>
                  </div>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('progress')}>
                    Open Exports
                  </button>
                </div>
              </>
            )}

            <button type="button" className="btn btn-danger" onClick={onLogout}>
              <LogOut size={16} /> Sign Out of Session
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
