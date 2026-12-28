import React, { useEffect, useState } from 'react'
import { BarChart3, Sparkles, Download, Database, Flame, Clock, Eye, CheckCircle2, XCircle, X } from 'lucide-react'
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { apiRequest, getDownloadUrl } from '../api/client'

const EXPORT_FILES = [
  { name: 'student_performance.csv', desc: 'Overall student mastery, avg score & study hours' },
  { name: 'quiz_history.csv', desc: 'Every quiz attempt with score, date & duration' },
  { name: 'topic_mastery.csv', desc: 'Topic-by-topic accuracy & adaptive revision status' },
  { name: 'study_time.csv', desc: 'Daily study minutes/hours grouped by subject' },
  { name: 'study_sessions.csv', desc: 'Individual reading, quiz, chat & Teach Me sessions' },
  { name: 'README_POWER_BI.md', desc: 'Step-by-step Power BI Desktop connection guide' },
]

export default function ProgressPage() {
  const [data, setData] = useState(null)
  const [exportStatus, setExportStatus] = useState('')
  const [reviewDetail, setReviewDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadProgress = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await apiRequest('/api/analytics/progress')
      setData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadProgress()
  }, [])

  const handlePrepareExports = async () => {
    setError('')
    try {
      const res = await apiRequest('/api/analytics/exports')
      setExportStatus(`Exported ${res.files.length} files to ${res.exports_dir}`)
    } catch (err) {
      setError(err.message)
    }
  }

  const handleOpenReview = async (resultId) => {
    try {
      const res = await apiRequest(`/api/quiz/results/${resultId}`)
      setReviewDetail(res.result)
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) return <div className="card">Loading your analytics and progress...</div>
  if (error && !data) return <div className="alert alert-danger">{error}</div>
  if (!data) return null

  const answerPie = [
    { name: 'Correct', value: data.total_correct || 0, color: '#10b981' },
    { name: 'Incorrect', value: data.total_incorrect || 0, color: '#ef4444' },
  ]

  const attemptedTopics = (data.topic_accuracy || []).filter((t) => t.total_attempts > 0)

  return (
    <div>
      {error && <div className="alert alert-danger">{error}</div>}
      <div className="alert alert-info" style={{ alignItems: 'center' }}>
        <Sparkles size={20} />
        <div>
          <strong>Weekly AI Insight:</strong> {data.weekly_insight}
        </div>
      </div>

      <div className="grid-kpis">
        <div className="kpi-card">
          <div>
            <div className="kpi-value" style={{ color: 'var(--primary)' }}>{data.overall_mastery}%</div>
            <div className="kpi-label">Overall Mastery Score</div>
          </div>
        </div>
        <div className="kpi-card">
          <div>
            <div className="kpi-value" style={{ color: 'var(--success)' }}>{data.total_correct}</div>
            <div className="kpi-label">Correct Answers</div>
          </div>
        </div>
        <div className="kpi-card">
          <div>
            <div className="kpi-value" style={{ color: 'var(--danger)' }}>{data.total_incorrect}</div>
            <div className="kpi-label">Incorrect Answers</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'var(--primary-soft)', color: 'var(--primary)' }}><Clock size={20} /></div>
          <div>
            <div className="kpi-value">{data.total_study_hours}h</div>
            <div className="kpi-label">Total Study Hours</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}><Flame size={20} /></div>
          <div>
            <div className="kpi-value">{data.learning_streak}d</div>
            <div className="kpi-label">Learning Streak</div>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Progress Over Time (Quiz Scores)</h3>
          </div>
          <div style={{ width: '100%', height: 250 }}>
            <ResponsiveContainer>
              <LineChart data={data.progress_over_time}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="attempt" stroke="var(--text-muted)" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="var(--text-muted)" fontSize={12} />
                <Tooltip />
                <Line type="monotone" dataKey="score" name="Score %" stroke="#4f46e5" strokeWidth={3} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Correct vs Incorrect Breakdown</h3>
          </div>
          <div style={{ width: '100%', height: 250 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={answerPie} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={55} outerRadius={85} paddingAngle={4}>
                  {answerPie.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Subject-Wise Mastery</h3>
          </div>
          <div style={{ width: '100%', height: 260 }}>
            <ResponsiveContainer>
              <BarChart data={data.subject_mastery}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="module" hide />
                <YAxis domain={[0, 100]} stroke="var(--text-muted)" fontSize={12} />
                <Tooltip />
                <Bar dataKey="mastery" name="Mastery %" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Weak Topic Heatmap</h3>
          </div>
          {attemptedTopics.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>Take quizzes to light up your topic mastery heatmap.</p>
          ) : (
            <div className="heatmap-grid">
              {attemptedTopics.map((t) => {
                const bg =
                  t.accuracy < 50
                    ? 'var(--danger-soft)'
                    : t.accuracy < 75
                    ? 'var(--warning-soft)'
                    : 'var(--success-soft)'
                const color =
                  t.accuracy < 50
                    ? 'var(--danger)'
                    : t.accuracy < 75
                    ? 'var(--warning)'
                    : 'var(--success)'
                return (
                  <div key={t.id} className="heatmap-cell" style={{ background: bg }}>
                    <strong style={{ fontSize: '0.84rem' }}>{t.name}</strong>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', color }}>
                      <span>{t.revision_status}</span>
                      <strong>{t.accuracy}%</strong>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* Power BI Integration Section */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <Database size={18} color="var(--primary)" /> Microsoft Power BI Analytics Export
            </h3>
            <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>
              Download normalized CSV datasets ready for Power BI Desktop modeling and visualizations.
            </span>
          </div>
          <button type="button" className="btn btn-primary btn-sm" onClick={handlePrepareExports}>
            <BarChart3 size={15} /> Refresh Exports Folder
          </button>
        </div>

        {exportStatus && <div className="alert alert-success">{exportStatus}</div>}

        <div className="grid-3">
          {EXPORT_FILES.map((f) => (
            <div key={f.name} style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 10 }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: '0.9rem' }}>{f.name}</div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{f.desc}</div>
              </div>
              <a className="btn btn-secondary btn-sm" href={getDownloadUrl(`/api/analytics/exports/${f.name}`)} download={f.name}>
                <Download size={14} /> Download
              </a>
            </div>
          ))}
        </div>
      </div>

      {/* Quiz History Table */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Quiz History ({data.quiz_history.length})</h3>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Quiz</th>
                <th>Score</th>
                <th>Correct / Total</th>
                <th>Completed At</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {data.quiz_history.map((q) => (
                <tr key={q.id}>
                  <td><strong>{q.title}</strong></td>
                  <td>
                    <span className={`badge ${q.score_percent >= 75 ? 'badge-success' : q.score_percent >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                      {q.score_percent}%
                    </span>
                  </td>
                  <td>{q.correct_answers} / {q.total_questions}</td>
                  <td>{new Date(q.completed_at).toLocaleString()}</td>
                  <td>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleOpenReview(q.id)}>
                      <Eye size={13} /> View
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {reviewDetail && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setReviewDetail(null)}>
          <div className="modal-card" style={{ maxWidth: 680, maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ marginBottom: 14 }}>
              <div>
                <h3 style={{ fontSize: '1.05rem' }}>{reviewDetail.title}</h3>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  Score: {reviewDetail.score_percent}% ({reviewDetail.correct_answers}/{reviewDetail.total_questions})
                </span>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setReviewDetail(null)}>
                <X size={14} />
              </button>
            </div>
            {!reviewDetail.details?.length ? (
              <p style={{ color: 'var(--text-muted)' }}>No per-question details saved for this quiz.</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {reviewDetail.details.map((d, idx) => (
                  <div
                    key={d.id || idx}
                    style={{
                      padding: 12,
                      borderRadius: 10,
                      background: d.is_correct ? 'var(--success-soft)' : 'var(--danger-soft)',
                      border: `1px solid ${d.is_correct ? 'rgba(16,185,129,0.3)' : 'rgba(239,68,68,0.3)'}`,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 600, marginBottom: 4 }}>
                      {d.is_correct ? <CheckCircle2 size={16} color="var(--success)" /> : <XCircle size={16} color="var(--danger)" />}
                      <span>Q{idx + 1}: {d.question_text}</span>
                    </div>
                    <div style={{ fontSize: '0.83rem' }}>
                      <strong>Your answer:</strong> {typeof d.user_answer === 'object' ? JSON.stringify(d.user_answer) : (d.user_answer || '(No answer)')}
                    </div>
                    <div style={{ fontSize: '0.83rem' }}>
                      <strong>Correct answer:</strong> {typeof d.correct_answer === 'object' ? JSON.stringify(d.correct_answer) : d.correct_answer}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
