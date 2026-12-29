import React, { useEffect, useState } from 'react'
import {
  FileText,
  BookOpen,
  CheckCircle2,
  Award,
  Clock,
  Flame,
  AlertTriangle,
  Sparkles,
  ArrowRight,
  Activity,
} from 'lucide-react'
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { apiRequest } from '../api/client'

export default function DashboardPage({ onNavigate, onPracticeWeakTopics }) {
  const [data, setData] = useState(null)
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadingStarter, setLoadingStarter] = useState(false)
  const [starterNotice, setStarterNotice] = useState('')
  const [error, setError] = useState('')

  const loadDashboard = async () => {
    setLoading(true)
    try {
      const [res, docsRes] = await Promise.all([
        apiRequest('/api/analytics/dashboard'),
        apiRequest('/api/notes/documents'),
      ])
      setData(res)
      setDocuments(docsRes?.documents || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleLoadStarterWorkspace = async () => {
    setLoadingStarter(true)
    setStarterNotice('')
    try {
      await apiRequest('/api/auth/load-samples?include_demo_analytics=true', { method: 'POST' })
      setStarterNotice('Starter multi-subject notes, sample Concept Notebook, flashcards, and progress metrics loaded!')
      await loadDashboard()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoadingStarter(false)
    }
  }

  useEffect(() => {
    loadDashboard()
  }, [])

  if (loading) return <div className="card">Loading your learning dashboard...</div>
  if (error) return <div className="alert alert-danger">{error}</div>
  if (!data) return null

  const { kpis, weakest_topics, recent_activities, weekly_progress, subject_performance, recommendations } = data

  const kpiCards = [
    { label: 'Uploaded Documents', value: kpis.total_documents, icon: FileText, bg: 'var(--primary-soft)', color: 'var(--primary)' },
    { label: 'Topics Studied', value: kpis.topics_studied, icon: BookOpen, bg: 'rgba(14,165,233,0.14)', color: 'var(--accent)' },
    { label: 'Quizzes Attempted', value: kpis.quizzes_attempted, icon: CheckCircle2, bg: 'var(--success-soft)', color: 'var(--success)' },
    { label: 'Average Quiz Score', value: `${kpis.average_quiz_score}%`, icon: Award, bg: 'var(--warning-soft)', color: 'var(--warning)' },
    { label: 'Total Study Hours', value: `${kpis.total_study_hours}h`, icon: Clock, bg: 'rgba(124,58,237,0.14)', color: '#7c3aed' },
    { label: 'Learning Streak', value: `${kpis.learning_streak}d`, icon: Flame, bg: 'var(--danger-soft)', color: 'var(--danger)' },
  ]

  return (
    <div>
      {starterNotice && <div className="alert alert-success">{starterNotice}</div>}

      {kpis.quizzes_attempted === 0 && (
        <div className="card" style={{ marginBottom: 20, borderLeft: '4px solid var(--primary)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
            <div>
              <h3 className="card-title" style={{ marginBottom: 4 }}>
                <Sparkles size={18} color="var(--primary)" />{' '}
                {kpis.total_documents === 0
                  ? 'Fresh Study Workspace — Upload PDFs or Start Creating Notes'
                  : `${kpis.total_documents} Uploaded PDFs Ready — Try a Quiz or Load Demo Progress`}
              </h3>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', margin: 0 }}>
                {kpis.total_documents === 0
                  ? 'All stats start at 0 for new students. Upload your own PDFs/notes, search Google PDF links, or optionally load starter multi-subject sample data.'
                  : `Your library includes ${kpis.total_documents} multi-subject PDF documents. Load demo analytics or start practicing right away.`}
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => onNavigate('notes')}>
                Upload PDF / Notes
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('notebook')}>
                Open Concept Notebook
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleLoadStarterWorkspace}
                disabled={loadingStarter}
              >
                <Sparkles size={14} /> {loadingStarter ? 'Loading Sample Data...' : 'Load Sample Data'}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="grid-kpis">
        {kpiCards.map((k) => {
          const Icon = k.icon
          return (
            <div key={k.label} className="kpi-card">
              <div className="kpi-icon" style={{ background: k.bg, color: k.color }}>
                <Icon size={22} />
              </div>
              <div>
                <div className="kpi-value">{k.value}</div>
                <div className="kpi-label">{k.label}</div>
              </div>
            </div>
          )
        })}
      </div>

      {documents.length > 0 && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <h3 className="card-title">
              <FileText size={18} color="var(--primary)" /> Uploaded PDFs &amp; Stored Notes ({documents.length})
            </h3>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('notes')}>
                Open Notes &amp; AI Studio
              </button>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => onNavigate('quiz')}>
                Practice Quiz
              </button>
            </div>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {documents.slice(0, 8).map((doc) => (
              <button
                key={doc.id || doc.title}
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onNavigate('notes')}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
              >
                <span className="badge badge-primary" style={{ fontSize: '0.68rem' }}>
                  {(doc.file_type || 'PDF').toUpperCase()}
                </span>
                <span>{doc.title}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Weekly Learning Progress</h3>
            <span className="badge badge-primary">Last 7 Days</span>
          </div>
          <div style={{ width: '100%', height: 250 }}>
            <ResponsiveContainer>
              <AreaChart data={weekly_progress}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="day" stroke="var(--text-muted)" fontSize={12} />
                <YAxis stroke="var(--text-muted)" fontSize={12} />
                <Tooltip />
                <Area type="monotone" dataKey="study_hours" name="Study Hours" stroke="#4f46e5" fill="#4f46e5" fillOpacity={0.18} />
                <Area type="monotone" dataKey="quiz_score" name="Quiz Avg (%)" stroke="#10b981" fill="#10b981" fillOpacity={0.12} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Subject Performance</h3>
            <span className="badge badge-neutral">Mastery %</span>
          </div>
          <div style={{ width: '100%', height: 250 }}>
            <ResponsiveContainer>
              <BarChart data={subject_performance}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="module" stroke="var(--text-muted)" fontSize={11} />
                <YAxis domain={[0, 100]} stroke="var(--text-muted)" fontSize={12} />
                <Tooltip />
                <Bar dataKey="mastery" name="Mastery %" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <AlertTriangle size={18} color="var(--warning)" /> Weakest Topics
            </h3>
            <button type="button" className="btn btn-primary btn-sm" onClick={onPracticeWeakTopics}>
              Practice My Weak Topics
            </button>
          </div>
          {weakest_topics.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
              Take a quiz or load demo analytics in Settings to see weak-topic detection in action.
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {weakest_topics.map((t) => (
                <div key={t.id} style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <strong>{t.name}</strong>
                    <span className={`badge ${t.accuracy < 50 ? 'badge-danger' : t.accuracy < 75 ? 'badge-warning' : 'badge-success'}`}>
                      {t.correct_attempts}/{t.total_attempts} ({t.accuracy}%)
                    </span>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${t.accuracy}%`,
                        background: t.accuracy < 50 ? 'var(--danger)' : t.accuracy < 75 ? 'var(--warning)' : 'var(--success)',
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Sparkles size={18} color="var(--primary)" /> Personalized Recommendations
            </h3>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 18 }}>
            {recommendations.map((rec, idx) => (
              <div
                key={idx}
                style={{
                  padding: 12,
                  borderRadius: 10,
                  background: 'var(--primary-soft)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 10,
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, fontSize: '0.92rem' }}>{rec.title}</div>
                  <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>{rec.reason}</div>
                </div>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => rec.action === 'Practice My Weak Topics' ? onPracticeWeakTopics() : onNavigate(rec.target_tab)}
                >
                  {rec.action} <ArrowRight size={14} />
                </button>
              </div>
            ))}
          </div>

          <h4 style={{ fontSize: '0.92rem', marginBottom: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
            <Activity size={16} /> Recent Activities
          </h4>
          {recent_activities.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>No recent study sessions logged yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {recent_activities.slice(0, 5).map((act) => (
                <div key={act.id} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem', paddingBottom: 6, borderBottom: '1px solid var(--border)' }}>
                  <span>{act.description}</span>
                  <span style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap', marginLeft: 10 }}>{act.duration_minutes}m</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
