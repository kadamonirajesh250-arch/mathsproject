import React, { useEffect, useState } from 'react'
import {
  ShieldCheck,
  Users,
  FileText,
  CheckCircle2,
  Award,
  Clock,
  Upload,
  RefreshCw,
  Eye,
  Search,
  BookOpen,
} from 'lucide-react'
import { apiRequest } from '../api/client'

export default function AdminPage() {
  const [overview, setOverview] = useState(null)
  const [selectedStudent, setSelectedStudent] = useState(null)
  const [studentDetail, setStudentDetail] = useState(null)
  const [searchTerm, setSearchTerm] = useState('')

  const [uploadFile, setUploadFile] = useState(null)
  const [uploadTitle, setUploadTitle] = useState('')
  const [uploadSubject, setUploadSubject] = useState('General')
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })

  const loadOverview = async () => {
    setLoading(true)
    try {
      const ovRes = await apiRequest('/api/admin/overview')
      setOverview(ovRes)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadOverview()
  }, [])

  const handleInspectStudent = async (studentId) => {
    setSelectedStudent(studentId)
    setStudentDetail(null)
    try {
      const res = await apiRequest(`/api/admin/students/${studentId}`)
      setStudentDetail(res)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleUploadToAll = async (e) => {
    e.preventDefault()
    if (!uploadFile) {
      setMessage({ type: 'warning', text: 'Please select a PDF or TXT file first.' })
      return
    }
    setActionLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const form = new FormData()
      form.append('file', uploadFile)
      form.append('title', uploadTitle)
      form.append('subject_name', uploadSubject.trim() || 'General')
      form.append('module_name', uploadSubject.trim() || 'General')
      const res = await apiRequest('/api/admin/upload-note-pdf', {
        method: 'POST',
        body: form,
      })
      setUploadFile(null)
      setUploadTitle('')
      setMessage({
        type: 'success',
        text: `Pushed "${res.title}" to Stored Notes for all ${res.students_updated} student(s).`,
      })
      await loadOverview()
      if (selectedStudent) await handleInspectStudent(selectedStudent)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  if (loading && !overview) {
    return <div className="card">Loading Admin Dashboard...</div>
  }

  const stats = overview?.stats || {}
  const students = (overview?.students || []).filter((s) => {
    if (!searchTerm.trim()) return true
    const q = searchTerm.toLowerCase()
    return (
      s.name.toLowerCase().includes(q) ||
      s.username.toLowerCase().includes(q) ||
      s.email.toLowerCase().includes(q)
    )
  })

  const kpis = [
    { label: 'Total Students', value: stats.total_students ?? 0, icon: Users, bg: 'var(--primary-soft)', color: 'var(--primary)' },
    { label: 'Active Subjects', value: stats.subjects_count ?? 0, icon: BookOpen, bg: 'rgba(14,165,233,0.14)', color: 'var(--accent)' },
    { label: 'Student Notes Total', value: stats.total_documents ?? 0, icon: FileText, bg: 'var(--success-soft)', color: 'var(--success)' },
    { label: 'Quizzes Attempted', value: stats.total_quizzes ?? 0, icon: CheckCircle2, bg: 'var(--warning-soft)', color: 'var(--warning)' },
    { label: 'Platform Avg Score', value: `${stats.platform_average_score ?? 0}%`, icon: Award, bg: 'rgba(124,58,237,0.14)', color: '#7c3aed' },
    { label: 'Total Study Hours', value: `${stats.total_study_hours ?? 0}h`, icon: Clock, bg: 'var(--danger-soft)', color: 'var(--danger)' },
  ]

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      <div className="grid-kpis">
        {kpis.map((k) => {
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

      {/* All Students Table */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <ShieldCheck size={19} color="var(--primary)" /> All Students ({students.length})
            </h3>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Monitor student notes, quiz scores, weak topics, and study hours. Click View Details to inspect any student.
            </span>
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <div style={{ position: 'relative', minWidth: 220 }}>
              <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 32 }}
                placeholder="Search student name or username..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadOverview} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {students.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No matching student accounts found.</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Notes (PDFs)</th>
                  <th>Quizzes</th>
                  <th>Avg Score</th>
                  <th>Study Hours</th>
                  <th>Weak Topics</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {students.map((st) => (
                  <tr key={st.id}>
                    <td>
                      <strong>{st.name}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        @{st.username} • {st.email || 'no email'}
                      </div>
                    </td>
                    <td>
                      <strong>{st.documents_count}</strong> ({st.pdf_count} PDFs)
                    </td>
                    <td>{st.quizzes_attempted}</td>
                    <td>
                      <span
                        className={`badge ${
                          st.quizzes_attempted === 0
                            ? 'badge-neutral'
                            : st.average_score >= 75
                            ? 'badge-success'
                            : st.average_score >= 50
                            ? 'badge-warning'
                            : 'badge-danger'
                        }`}
                      >
                        {st.average_score}%
                      </span>
                    </td>
                    <td>{st.total_study_hours}h</td>
                    <td>
                      <span className={`badge ${st.weak_topics_count > 0 ? 'badge-warning' : 'badge-success'}`}>
                        {st.weak_topics_count} weak
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className={`btn btn-sm ${selectedStudent === st.id ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => handleInspectStudent(st.id)}
                      >
                        <Eye size={14} /> View Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Selected Student Inspector */}
      {selectedStudent && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <h3 className="card-title">
              Student Details: {studentDetail?.student?.name || 'Loading...'}
            </h3>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setSelectedStudent(null); setStudentDetail(null) }}>
              Close
            </button>
          </div>
          {!studentDetail ? (
            <p style={{ color: 'var(--text-muted)' }}>Loading student analytics...</p>
          ) : (
            <div className="grid-2">
              <div>
                <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>
                  Stored Notes ({studentDetail.documents.length})
                </h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 260, overflowY: 'auto' }}>
                  {studentDetail.documents.map((d) => (
                    <div
                      key={d.id}
                      style={{
                        padding: '8px 10px',
                        borderRadius: 8,
                        background: 'var(--surface-alt)',
                        border: '1px solid var(--border)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        gap: 8,
                        fontSize: '0.84rem',
                      }}
                    >
                      <div>
                        <strong>{d.title}</strong>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{d.subject_name || d.module_name}</div>
                      </div>
                      <span className="badge badge-primary">{d.file_type.toUpperCase()}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>
                  Quiz History ({studentDetail.quiz_history.length}) &amp; Topic Mastery ({studentDetail.topics.length})
                </h4>
                {studentDetail.quiz_history.length === 0 && studentDetail.topics.length === 0 ? (
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>
                    This student has not completed any quizzes yet.
                  </p>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 260, overflowY: 'auto' }}>
                    {studentDetail.quiz_history.map((q) => (
                      <div
                        key={q.id}
                        style={{
                          padding: '8px 10px',
                          borderRadius: 8,
                          background: 'var(--surface-alt)',
                          border: '1px solid var(--border)',
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '0.84rem',
                        }}
                      >
                        <span>{q.title}</span>
                        <span className={`badge ${q.score_percent >= 75 ? 'badge-success' : q.score_percent >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                          {q.score_percent}% ({q.correct_answers}/{q.total_questions})
                        </span>
                      </div>
                    ))}
                    {studentDetail.topics.map((t) => (
                      <div
                        key={t.id}
                        style={{
                          padding: '8px 10px',
                          borderRadius: 8,
                          background: 'var(--surface-alt)',
                          border: '1px solid var(--border)',
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '0.82rem',
                        }}
                      >
                        <span>{t.name}</span>
                        <span className="badge badge-neutral">
                          {t.accuracy}% ({t.revision_status})
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Push New PDF to Students (Any Subject) */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Upload size={18} color="var(--primary)" /> Push New PDF Note to All Students
          </h3>
        </div>
        <form onSubmit={handleUploadToAll} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div>
              <label className="field-label">Subject Name (Any Subject)</label>
              <input
                className="input"
                placeholder="e.g. Computer Science, Physics, History..."
                value={uploadSubject}
                onChange={(e) => setUploadSubject(e.target.value)}
              />
            </div>
            <div>
              <label className="field-label">Note Title (optional)</label>
              <input
                className="input"
                placeholder="e.g. Exam Formula Sheet"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
              />
            </div>
          </div>
          <div>
            <label className="field-label">Select PDF or TXT File</label>
            <input
              className="input"
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={actionLoading}>
            <Upload size={15} /> {actionLoading ? 'Uploading...' : 'Upload & Add to All Students Notes'}
          </button>
        </form>
      </div>
    </div>
  )
}
