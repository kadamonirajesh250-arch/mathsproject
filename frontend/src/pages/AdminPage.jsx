import React, { useEffect, useMemo, useState } from 'react'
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
  Download,
  UserX,
  UserCheck,
  UserPlus,
  Trash2,
  KeyRound,
  Activity,
} from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { apiRequest, getDownloadUrl } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'

export default function AdminPage() {
  const [overview, setOverview] = useState(null)
  const [selectedStudent, setSelectedStudent] = useState(null)
  const [studentDetail, setStudentDetail] = useState(null)
  const [searchTerm, setSearchTerm] = useState('')
  const [statusFilter, setStatusFilter] = useState('all') // all | active | suspended | weak
  const [sortBy, setSortBy] = useState('newest') // newest | name | score | hours | notes

  const [uploadFile, setUploadFile] = useState(null)
  const [uploadTitle, setUploadTitle] = useState('')
  const [uploadSubject, setUploadSubject] = useState('General')
  const [targetStudentId, setTargetStudentId] = useState('')
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })

  // Confirmation, password reset & add student modals
  const [confirmState, setConfirmState] = useState(null)
  const [resetTarget, setResetTarget] = useState(null)
  const [resetPasswordVal, setResetPasswordVal] = useState('')
  const [showAddStudent, setShowAddStudent] = useState(false)
  const [newStudent, setNewStudent] = useState({ username: '', name: '', email: '', password: '' })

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

  const handleToggleStatus = async (student) => {
    setActionLoading(true)
    try {
      const nextActive = !student.is_active
      await apiRequest(`/api/admin/students/${student.id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: nextActive }),
      })
      setMessage({
        type: 'success',
        text: `${student.name} (@${student.username}) has been ${nextActive ? 'reactivated' : 'suspended'}.`,
      })
      setConfirmState(null)
      await loadOverview()
      if (selectedStudent === student.id) await handleInspectStudent(student.id)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  const handleDeleteStudent = async (student) => {
    setActionLoading(true)
    try {
      await apiRequest(`/api/admin/students/${student.id}`, { method: 'DELETE' })
      setMessage({ type: 'success', text: `Deleted student account @${student.username}.` })
      if (selectedStudent === student.id) {
        setSelectedStudent(null)
        setStudentDetail(null)
      }
      setConfirmState(null)
      await loadOverview()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  const handleResetPasswordSubmit = async (e) => {
    e.preventDefault()
    if (!resetTarget || resetPasswordVal.length < 6) {
      setMessage({ type: 'danger', text: 'New password must be at least 6 characters.' })
      return
    }
    setActionLoading(true)
    try {
      await apiRequest(`/api/admin/students/${resetTarget.id}/reset-password`, {
        method: 'POST',
        body: JSON.stringify({ new_password: resetPasswordVal }),
      })
      setMessage({
        type: 'success',
        text: `Password reset for @${resetTarget.username}. Active sessions were signed out.`,
      })
      setResetTarget(null)
      setResetPasswordVal('')
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  const handleAddStudentSubmit = async (e) => {
    e.preventDefault()
    if (newStudent.password.length < 6) {
      setMessage({ type: 'danger', text: 'Password must be at least 6 characters.' })
      return
    }
    setActionLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/admin/students', {
        method: 'POST',
        body: JSON.stringify({
          username: newStudent.username.trim(),
          name: newStudent.name.trim(),
          email: newStudent.email.trim(),
          password: newStudent.password,
        }),
      })
      setShowAddStudent(false)
      setNewStudent({ username: '', name: '', email: '', password: '' })
      setMessage({
        type: 'success',
        text: `Student account @${res.student.username} created with all metrics initialized at 0.`,
      })
      await loadOverview()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  const handleUploadToStudents = async (e) => {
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
      if (targetStudentId) form.append('target_student_id', targetStudentId)

      const res = await apiRequest('/api/admin/upload-note-pdf', {
        method: 'POST',
        body: form,
      })
      setUploadFile(null)
      setUploadTitle('')
      setMessage({
        type: 'success',
        text: `Distributed "${res.title}" to Stored Notes for ${res.students_updated} student(s).`,
      })
      await loadOverview()
      if (selectedStudent) await handleInspectStudent(selectedStudent)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setActionLoading(false)
    }
  }

  const allStudents = overview?.students || []
  const filteredStudents = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    const list = allStudents.filter((s) => {
      const matchesSearch =
        !q ||
        s.name.toLowerCase().includes(q) ||
        s.username.toLowerCase().includes(q) ||
        s.email.toLowerCase().includes(q)
      if (!matchesSearch) return false
      if (statusFilter === 'active') return s.is_active
      if (statusFilter === 'suspended') return !s.is_active
      if (statusFilter === 'weak') return s.weak_topics_count > 0
      return true
    })

    list.sort((a, b) => {
      if (sortBy === 'score') return b.average_score - a.average_score
      if (sortBy === 'hours') return b.total_study_hours - a.total_study_hours
      if (sortBy === 'notes') return b.documents_count - a.documents_count
      if (sortBy === 'name') return a.name.localeCompare(b.name)
      return (b.created_at || '').localeCompare(a.created_at || '')
    })
    return list
  }, [allStudents, searchTerm, statusFilter, sortBy])

  if (loading && !overview) {
    return <div className="card">Loading Admin Dashboard...</div>
  }

  const stats = overview?.stats || {}
  const subjectDist = overview?.subject_distribution || []
  const recentActivity = overview?.recent_activity || []

  const kpis = [
    { label: `Students (${stats.active_students ?? 0} Active)`, value: stats.total_students ?? 0, icon: Users, bg: 'var(--primary-soft)', color: 'var(--primary)' },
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

      {/* Platform Analytics & Activity Monitoring */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Notes Distribution Across Subjects</h3>
            <span className="badge badge-primary">Platform Overview</span>
          </div>
          {subjectDist.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No documents stored across students yet.</p>
          ) : (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <BarChart data={subjectDist}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="subject" stroke="var(--text-muted)" fontSize={11} />
                  <YAxis allowDecimals={false} stroke="var(--text-muted)" fontSize={12} />
                  <Tooltip />
                  <Bar dataKey="documents" name="Stored Notes" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Activity size={18} color="var(--accent)" /> Recent Platform Activity
            </h3>
          </div>
          {recentActivity.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No recent student study sessions logged yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 220, overflowY: 'auto' }}>
              {recentActivity.map((act) => (
                <div key={act.id} style={{ padding: '8px 10px', borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: '0.84rem', fontWeight: 600 }}>
                      {act.student_name} <span style={{ fontWeight: 400, color: 'var(--text-muted)' }}>(@{act.username})</span>
                    </div>
                    <div style={{ fontSize: '0.77rem', color: 'var(--text-muted)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {act.description}
                    </div>
                  </div>
                  <span className="badge badge-neutral">{act.duration_minutes}m</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* All Students Management Table */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <ShieldCheck size={19} color="var(--primary)" /> Student &amp; Account Management ({filteredStudents.length})
            </h3>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Newly created students appear automatically starting at 0. Inspect analytics, manage accounts, or export reports.
            </span>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <div style={{ position: 'relative', minWidth: 200 }}>
              <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 32 }}
                placeholder="Search student..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            <select className="select" style={{ width: 'auto' }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All Statuses</option>
              <option value="active">Active Only</option>
              <option value="suspended">Suspended Only</option>
              <option value="weak">Has Weak Topics</option>
            </select>
            <select className="select" style={{ width: 'auto' }} value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="newest">Sort: Newest First</option>
              <option value="name">Sort: Name</option>
              <option value="score">Sort: Highest Score</option>
              <option value="hours">Sort: Study Hours</option>
              <option value="notes">Sort: Notes Count</option>
            </select>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowAddStudent(true)}>
              <UserPlus size={14} /> Add Student
            </button>
            <a
              className="btn btn-secondary btn-sm"
              href={getDownloadUrl('/api/admin/export-report')}
              download="study_buddy_admin_report.csv"
            >
              <Download size={14} /> Export CSV
            </a>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadOverview} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {filteredStudents.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>No matching student accounts found.</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Status</th>
                  <th>Notes (PDFs)</th>
                  <th>Quizzes</th>
                  <th>Avg Score</th>
                  <th>Study Hours</th>
                  <th>Weak Topics</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredStudents.map((st) => (
                  <tr key={st.id}>
                    <td>
                      <strong>{st.name}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        @{st.username} • {st.email || 'no email'}
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${st.is_active ? 'badge-success' : 'badge-danger'}`}>
                        {st.is_active ? 'Active' : 'Suspended'}
                      </span>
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
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className={`btn btn-sm ${selectedStudent === st.id ? 'btn-primary' : 'btn-secondary'}`}
                          onClick={() => handleInspectStudent(st.id)}
                          title="View Details"
                        >
                          <Eye size={14} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() =>
                            setConfirmState({
                              title: st.is_active ? 'Suspend Student Account?' : 'Reactivate Student Account?',
                              message: st.is_active
                                ? `Suspend @${st.username}? They will be immediately signed out and blocked from logging in until reactivated.`
                                : `Reactivate @${st.username} so they can sign in again?`,
                              confirmLabel: st.is_active ? 'Suspend' : 'Reactivate',
                              variant: st.is_active ? 'danger' : 'warning',
                              onConfirm: () => handleToggleStatus(st),
                            })
                          }
                          title={st.is_active ? 'Suspend account' : 'Reactivate account'}
                        >
                          {st.is_active ? <UserX size={14} /> : <UserCheck size={14} />}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => { setResetTarget(st); setResetPasswordVal('') }}
                          title="Reset password"
                        >
                          <KeyRound size={14} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() =>
                            setConfirmState({
                              title: 'Delete Student Account?',
                              message: `Permanently delete ${st.name} (@${st.username}) and all their stored notes, quizzes, flashcards, and study plans? This cannot be undone.`,
                              confirmLabel: 'Delete Permanently',
                              variant: 'danger',
                              onConfirm: () => handleDeleteStudent(st),
                            })
                          }
                          title="Delete student"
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
                  {studentDetail.documents.length === 0 ? (
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.84rem' }}>No notes stored yet.</p>
                  ) : studentDetail.documents.map((d) => (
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

      {/* Push New PDF to Students */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Upload size={18} color="var(--primary)" /> Distribute Study PDF / TXT to Students
          </h3>
        </div>
        <form onSubmit={handleUploadToStudents} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 10 }}>
            <div>
              <label className="field-label">Target Audience</label>
              <select className="select" value={targetStudentId} onChange={(e) => setTargetStudentId(e.target.value)}>
                <option value="">All Students ({allStudents.length})</option>
                {allStudents.map((s) => (
                  <option key={s.id} value={s.id}>{s.name} (@{s.username})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label">Subject Name (Any Subject)</label>
              <input
                className="input"
                placeholder="e.g. Computer Science, Physics..."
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
            <label className="field-label">Select PDF or TXT File (max 15 MB)</label>
            <input
              className="input"
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={actionLoading}>
            <Upload size={15} /> {actionLoading ? 'Uploading...' : 'Distribute Notes to Students'}
          </button>
        </form>
      </div>

      <ConfirmModal
        open={Boolean(confirmState)}
        title={confirmState?.title}
        message={confirmState?.message}
        confirmLabel={confirmState?.confirmLabel}
        variant={confirmState?.variant || 'danger'}
        loading={actionLoading}
        onConfirm={confirmState?.onConfirm}
        onCancel={() => setConfirmState(null)}
      />

      {resetTarget && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => !actionLoading && setResetTarget(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ marginBottom: 12 }}>
              <h3 style={{ fontSize: '1.05rem' }}>Reset Password: @{resetTarget.username}</h3>
            </div>
            <form onSubmit={handleResetPasswordSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <label className="field-label">New Password (min. 6 characters)</label>
                <input
                  className="input"
                  type="password"
                  value={resetPasswordVal}
                  onChange={(e) => setResetPasswordVal(e.target.value)}
                  placeholder="Enter new password"
                  minLength={6}
                  required
                  autoFocus
                />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className="btn btn-secondary" onClick={() => setResetTarget(null)} disabled={actionLoading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={actionLoading}>
                  {actionLoading ? 'Resetting...' : 'Reset Password'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showAddStudent && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => !actionLoading && setShowAddStudent(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ marginBottom: 12 }}>
              <h3 style={{ fontSize: '1.05rem' }}>Add New Student Account (Starts at 0)</h3>
            </div>
            <form onSubmit={handleAddStudentSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div>
                <label className="field-label">Username</label>
                <input
                  className="input"
                  placeholder="e.g. ananya_cs"
                  value={newStudent.username}
                  onChange={(e) => setNewStudent((p) => ({ ...p, username: e.target.value }))}
                  required
                  autoFocus
                />
              </div>
              <div>
                <label className="field-label">Full Name</label>
                <input
                  className="input"
                  placeholder="Full name"
                  value={newStudent.name}
                  onChange={(e) => setNewStudent((p) => ({ ...p, name: e.target.value }))}
                  required
                />
              </div>
              <div>
                <label className="field-label">Email (optional)</label>
                <input
                  className="input"
                  type="email"
                  placeholder="student@university.edu"
                  value={newStudent.email}
                  onChange={(e) => setNewStudent((p) => ({ ...p, email: e.target.value }))}
                />
              </div>
              <div>
                <label className="field-label">Password (min. 6 characters)</label>
                <input
                  className="input"
                  type="password"
                  placeholder="Enter initial password"
                  value={newStudent.password}
                  onChange={(e) => setNewStudent((p) => ({ ...p, password: e.target.value }))}
                  minLength={6}
                  required
                />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowAddStudent(false)} disabled={actionLoading}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={actionLoading}>
                  {actionLoading ? 'Creating...' : 'Create Student'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
