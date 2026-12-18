import React, { useState } from 'react'
import { Settings, Key, CheckCircle2, Database, Sparkles, Sun, Moon, LogOut } from 'lucide-react'
import { apiRequest } from '../api/client'

export default function SettingsPage({ user, onUserUpdated, theme, onToggleTheme, onLogout, onNavigate }) {
  const [name, setName] = useState(user?.name || '')
  const [email, setEmail] = useState(user?.email || '')
  const [dailyGoal, setDailyGoal] = useState(user?.daily_study_goal_hours || 2.5)
  const [geminiKey, setGeminiKey] = useState('')
  const [testResult, setTestResult] = useState(null)
  const [testingGemini, setTestingGemini] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })
  const [saving, setSaving] = useState(false)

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
      onUserUpdated(res.user)
      setGeminiKey('')
      setMessage({ type: 'success', text: 'Profile and preferences saved!' })
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setSaving(false)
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
              <Settings size={18} color="var(--primary)" /> Student Profile & Preferences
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
              <label className="field-label">Daily Study Goal (Hours)</label>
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
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Key size={18} color="var(--accent)" /> AI Connection, Sample Data & Analytics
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

            <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
              <strong style={{ display: 'block', marginBottom: 6 }}>Sample Data & Demo Mode</strong>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleLoadDemo(false)}>
                  <Sparkles size={14} /> Load Sample Multi-Subject Notes
                </button>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => handleLoadDemo(true)}>
                  <Database size={14} /> Load Demo Progress & Weak Topics
                </button>
              </div>
            </div>

            <div style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <strong>Power BI CSV Exports</strong>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Download all 5 CSV datasets & README</div>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('progress')}>
                Open Exports
              </button>
            </div>

            <button type="button" className="btn btn-danger" onClick={onLogout}>
              <LogOut size={16} /> Sign Out of Session
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
