import React, { useEffect, useMemo, useState } from 'react'
import {
  History,
  Search,
  Eye,
  RotateCcw,
  Trash2,
  CheckCircle2,
  XCircle,
  Award,
  CheckSquare,
  Clock,
  ArrowLeft,
} from 'lucide-react'
import { apiRequest } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'

export default function QuizHistoryPage({ onRetakeQuiz, onStartNewQuiz }) {
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [difficultyFilter, setDifficultyFilter] = useState('All')
  const [scoreFilter, setScoreFilter] = useState('all') // all | passed | review
  const [selectedResult, setSelectedResult] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [error, setError] = useState('')

  const loadHistory = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await apiRequest('/api/quiz/list')
      setHistory(res.history || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadHistory()
  }, [])

  const handleReview = async (resultId) => {
    setDetailLoading(true)
    setError('')
    try {
      const res = await apiRequest(`/api/quiz/results/${resultId}`)
      setSelectedResult(res.result)
    } catch (err) {
      setError(err.message)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleDeleteResult = async (resultId) => {
    try {
      await apiRequest(`/api/quiz/results/${resultId}`, { method: 'DELETE' })
      if (selectedResult?.id === resultId) setSelectedResult(null)
      setConfirmDelete(null)
      await loadHistory()
    } catch (err) {
      setError(err.message)
    }
  }

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    return history.filter((h) => {
      if (q) {
        const hay = `${h.title} ${h.topic_name} ${h.subject_name || ''}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      if (difficultyFilter !== 'All' && h.difficulty !== difficultyFilter) return false
      if (scoreFilter === 'passed' && h.score_percent < 75) return false
      if (scoreFilter === 'review' && h.score_percent >= 75) return false
      return true
    })
  }, [history, searchTerm, difficultyFilter, scoreFilter])

  const stats = useMemo(() => {
    if (!history.length) {
      return { total: 0, avg: 0, best: 0, questions: 0 }
    }
    const avg = Math.round((history.reduce((acc, h) => acc + h.score_percent, 0) / history.length) * 10) / 10
    const best = Math.max(...history.map((h) => h.score_percent))
    const questions = history.reduce((acc, h) => acc + h.total_questions, 0)
    return { total: history.length, avg, best, questions }
  }, [history])

  if (selectedResult) {
    return (
      <div className="card">
        <div className="card-header">
          <div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ marginBottom: 8 }}
              onClick={() => setSelectedResult(null)}
            >
              <ArrowLeft size={14} /> Back to Quiz History
            </button>
            <h3 className="card-title">Quiz Review: {selectedResult.title}</h3>
            <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
              {selectedResult.subject_name} • {selectedResult.topic_name} • {selectedResult.difficulty} • Completed {new Date(selectedResult.completed_at).toLocaleString()}
            </span>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onRetakeQuiz && onRetakeQuiz(selectedResult.quiz_id)}
            >
              <RotateCcw size={14} /> Retake This Quiz
            </button>
          </div>
        </div>

        <div className="grid-kpis" style={{ marginBottom: 20 }}>
          <div className="kpi-card">
            <div>
              <div className="kpi-value" style={{ color: 'var(--primary)' }}>{selectedResult.score_percent}%</div>
              <div className="kpi-label">Score</div>
            </div>
          </div>
          <div className="kpi-card">
            <div>
              <div className="kpi-value" style={{ color: 'var(--success)' }}>{selectedResult.correct_answers}</div>
              <div className="kpi-label">Correct</div>
            </div>
          </div>
          <div className="kpi-card">
            <div>
              <div className="kpi-value" style={{ color: 'var(--danger)' }}>{selectedResult.wrong_answers}</div>
              <div className="kpi-label">Incorrect</div>
            </div>
          </div>
          <div className="kpi-card">
            <div>
              <div className="kpi-value">{selectedResult.time_spent_seconds}s</div>
              <div className="kpi-label">Time Spent</div>
            </div>
          </div>
        </div>

        {!selectedResult.details?.length ? (
          <p style={{ color: 'var(--text-muted)' }}>Detailed per-question answers were not saved for this older quiz attempt.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {selectedResult.details.map((d, idx) => (
              <div
                key={d.id || idx}
                style={{
                  padding: 14,
                  borderRadius: 12,
                  background: d.is_correct ? 'var(--success-soft)' : 'var(--danger-soft)',
                  border: `1px solid ${d.is_correct ? 'rgba(16,185,129,0.3)' : 'rgba(239,68,68,0.3)'}`,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                    {d.is_correct ? <CheckCircle2 size={18} color="var(--success)" /> : <XCircle size={18} color="var(--danger)" />}
                    <span>Q{idx + 1}: {d.question_text}</span>
                  </div>
                  {d.topic_name && <span className="badge badge-neutral">{d.topic_name}</span>}
                </div>
                <div style={{ fontSize: '0.86rem', marginBottom: 4 }}>
                  <strong>Your answer:</strong> {typeof d.user_answer === 'object' ? JSON.stringify(d.user_answer) : (d.user_answer || '(No answer)')}
                </div>
                <div style={{ fontSize: '0.86rem', marginBottom: 4 }}>
                  <strong>Correct answer:</strong> {typeof d.correct_answer === 'object' ? JSON.stringify(d.correct_answer) : d.correct_answer}
                </div>
                {d.explanation && (
                  <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                    <strong>Explanation:</strong> {d.explanation}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      {error && <div className="alert alert-danger">{error}</div>}

      <div className="grid-kpis">
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'var(--primary-soft)', color: 'var(--primary)' }}>
            <History size={20} />
          </div>
          <div>
            <div className="kpi-value">{stats.total}</div>
            <div className="kpi-label">Quizzes Completed</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}>
            <Award size={20} />
          </div>
          <div>
            <div className="kpi-value">{stats.avg}%</div>
            <div className="kpi-label">Average Score</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'var(--success-soft)', color: 'var(--success)' }}>
            <CheckCircle2 size={20} />
          </div>
          <div>
            <div className="kpi-value">{stats.best}%</div>
            <div className="kpi-label">Best Score</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon" style={{ background: 'rgba(14,165,233,0.14)', color: 'var(--accent)' }}>
            <CheckSquare size={20} />
          </div>
          <div>
            <div className="kpi-value">{stats.questions}</div>
            <div className="kpi-label">Questions Answered</div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <History size={18} color="var(--primary)" /> Quiz History ({filtered.length})
            </h3>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Review answers &amp; explanations from past quizzes or retake any quiz.
            </span>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative', minWidth: 200 }}>
              <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 32 }}
                placeholder="Search title, topic, subject..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <select className="select" style={{ width: 'auto' }} value={difficultyFilter} onChange={(e) => setDifficultyFilter(e.target.value)}>
              <option value="All">All Difficulties</option>
              <option value="Easy">Easy</option>
              <option value="Medium">Medium</option>
              <option value="Hard">Hard</option>
            </select>
            <select className="select" style={{ width: 'auto' }} value={scoreFilter} onChange={(e) => setScoreFilter(e.target.value)}>
              <option value="all">All Scores</option>
              <option value="passed">Passed (75%+)</option>
              <option value="review">Needs Review (&lt; 75%)</option>
            </select>
          </div>
        </div>

        {loading || detailLoading ? (
          <p style={{ color: 'var(--text-muted)' }}>{detailLoading ? 'Loading quiz review...' : 'Loading quiz history...'}</p>
        ) : filtered.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '24px 8px', color: 'var(--text-muted)' }}>
            <p style={{ marginBottom: 12 }}>
              {history.length === 0
                ? 'You have not completed any quizzes yet.'
                : 'No quiz history entries match your filters.'}
            </p>
            {history.length === 0 && onStartNewQuiz && (
              <button type="button" className="btn btn-primary btn-sm" onClick={onStartNewQuiz}>
                Take Your First Quiz
              </button>
            )}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Quiz &amp; Topics</th>
                  <th>Difficulty</th>
                  <th>Score</th>
                  <th>Correct / Total</th>
                  <th>Time</th>
                  <th>Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((h) => (
                  <tr key={h.result_id}>
                    <td>
                      <strong>{h.title}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        {h.subject_name || 'General'} • {h.topic_name}
                      </div>
                    </td>
                    <td>
                      <span className="badge badge-neutral">{h.difficulty}</span>
                    </td>
                    <td>
                      <span className={`badge ${h.score_percent >= 75 ? 'badge-success' : h.score_percent >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                        {h.score_percent}%
                      </span>
                    </td>
                    <td>{h.correct_answers} / {h.total_questions}</td>
                    <td>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <Clock size={13} color="var(--text-muted)" /> {Math.round(h.time_spent_seconds)}s
                      </span>
                    </td>
                    <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                      {new Date(h.completed_at).toLocaleString()}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleReview(h.result_id)}
                          title="Review answers & explanations"
                        >
                          <Eye size={14} /> Review
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => onRetakeQuiz && onRetakeQuiz(h.quiz_id)}
                          title="Retake this quiz"
                        >
                          <RotateCcw size={14} /> Retake
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => setConfirmDelete(h)}
                          title="Delete history entry"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmModal
        open={Boolean(confirmDelete)}
        title="Delete Quiz History Entry?"
        message={confirmDelete ? `Remove "${confirmDelete.title}" (${confirmDelete.score_percent}%) from your Quiz History?` : ''}
        confirmLabel="Delete Entry"
        onConfirm={() => confirmDelete && handleDeleteResult(confirmDelete.result_id)}
        onCancel={() => setConfirmDelete(null)}
      />
    </div>
  )
}
