import React, { useEffect, useState } from 'react'
import { AlertTriangle, TrendingUp, Play, Sparkles, Clock } from 'lucide-react'
import { apiRequest } from '../api/client'

export default function WeakTopicsPage({ onPracticeWeakTopics }) {
  const [topics, setTopics] = useState([])
  const [revisions, setRevisions] = useState([])
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState({ type: '', text: '' })

  const loadWeakTopics = async () => {
    setLoading(true)
    try {
      const res = await apiRequest('/api/analytics/weak-topics')
      setTopics(res.topics || [])
      setRevisions(res.recent_revisions || [])
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadWeakTopics()
  }, [])

  const handleLoadDemo = async () => {
    try {
      await apiRequest('/api/auth/load-samples?include_demo_analytics=true', { method: 'POST' })
      setMessage({
        type: 'success',
        text: 'Loaded versatile multi-subject demo mastery metrics across Computer Science, Biology, and Physics.',
      })
      await loadWeakTopics()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const attempted = topics.filter((t) => t.total_attempts > 0)
  const weakList = attempted.filter((t) => t.accuracy < 75)

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <AlertTriangle size={19} color="var(--danger)" /> Adaptive Weak Topic Detection & Spaced Repetition
            </h3>
            <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              Topics with lower accuracy or missed questions are automatically prioritized for sooner revision.
            </span>
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {attempted.length === 0 && (
              <button type="button" className="btn btn-secondary" onClick={handleLoadDemo}>
                <Sparkles size={15} /> Preview Sample Weak Topics
              </button>
            )}
            <button type="button" className="btn btn-primary" onClick={onPracticeWeakTopics}>
              <Play size={15} /> Practice My Weak Topics
            </button>
          </div>
        </div>

        {loading ? (
          <p>Analyzing your quiz & revision performance...</p>
        ) : attempted.length === 0 ? (
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            Complete a quiz in Quiz Practice (or click <strong>Preview Sample Weak Topics</strong>) to populate topic-wise mastery scores.
          </div>
        ) : (
          <div className="grid-3">
            {attempted.map((t) => {
              const badgeClass =
                t.revision_status === 'Critical'
                  ? 'badge-danger'
                  : t.revision_status === 'Needs Review'
                  ? 'badge-warning'
                  : 'badge-success'
              const barColor =
                t.accuracy < 50 ? 'var(--danger)' : t.accuracy < 75 ? 'var(--warning)' : 'var(--success)'
              return (
                <div key={t.id} style={{ padding: 16, borderRadius: 12, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8, marginBottom: 8 }}>
                    <div>
                      <h4 style={{ fontSize: '0.96rem' }}>{t.name}</h4>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t.module_name}</div>
                    </div>
                    <span className={`badge ${badgeClass}`}>{t.revision_status}</span>
                  </div>

                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem', marginBottom: 6 }}>
                    <span>Accuracy: <strong>{t.correct_attempts}/{t.total_attempts}</strong></span>
                    <strong>{t.accuracy}%</strong>
                  </div>
                  <div className="progress-track" style={{ marginBottom: 10 }}>
                    <div className="progress-fill" style={{ width: `${t.accuracy}%`, background: barColor }} />
                  </div>

                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                    <span>Missed Qs queued: {t.missed_questions_count}</span>
                    {t.improvement_delta !== 0 && (
                      <span style={{ color: t.improvement_delta > 0 ? 'var(--success)' : 'var(--danger)', fontWeight: 600 }}>
                        <TrendingUp size={12} style={{ verticalAlign: 'middle' }} /> {t.improvement_delta > 0 ? `+${t.improvement_delta}%` : `${t.improvement_delta}%`}
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">All Topics Mastery ({topics.length})</h3>
          </div>
          <div className="table-wrap" style={{ maxHeight: 380, overflowY: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Topic</th>
                  <th>Attempts</th>
                  <th>Mastery</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {topics.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong>{t.name}</strong>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{t.module_name}</div>
                    </td>
                    <td>{t.correct_attempts}/{t.total_attempts}</td>
                    <td>{t.accuracy}%</td>
                    <td>
                      <span className={`badge ${t.revision_status === 'Critical' ? 'badge-danger' : t.revision_status === 'Needs Review' ? 'badge-warning' : t.revision_status === 'Mastered' ? 'badge-success' : 'badge-neutral'}`}>
                        {t.revision_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Clock size={18} color="var(--accent)" /> Spaced-Repetition Revision Log
            </h3>
          </div>
          {revisions.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>
              Every quiz question and flashcard review updates your spaced-repetition schedule here.
              {weakList.length > 0 && ' Click Practice My Weak Topics above to start revising!'}
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 380, overflowY: 'auto' }}>
              {revisions.map((r) => (
                <div key={r.id} style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ fontWeight: 600, fontSize: '0.88rem' }}>{r.topic_name}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      {r.item_type} • Interval: {r.interval_days} day(s)
                    </div>
                  </div>
                  <span className={`badge ${r.is_correct ? 'badge-success' : 'badge-danger'}`}>
                    {r.rating}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
