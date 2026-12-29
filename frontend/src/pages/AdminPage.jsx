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
  ExternalLink,
  Layers,
  Sparkles,
  AlertTriangle,
  Trophy,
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

function formatShortDate(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}

function scoreBadgeClass(score) {
  if (score >= 75) return 'badge-success'
  if (score >= 50) return 'badge-warning'
  return 'badge-danger'
}

export default function AdminPage() {
  const [overview, setOverview] = useState(null)
  const [feedTab, setFeedTab] = useState('quizzes') // quizzes | updates | activity | chart
  const [selectedStudent, setSelectedStudent] = useState(null)
  const [studentDetail, setStudentDetail] = useState(null)
  const [detailTab, setDetailTab] = useState('quizzes') // quizzes | notes | notebooks | topics
  const [expandedQuizId, setExpandedQuizId] = useState(null)
  const [quizModalData, setQuizModalData] = useState(null)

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

  const handleInspectStudent = async (studentId, preferredTab = null) => {
    setSelectedStudent(studentId)
    setStudentDetail(null)
    setExpandedQuizId(null)
    if (preferredTab) setDetailTab(preferredTab)
    try {
      const res = await apiRequest(`/api/admin/students/${studentId}`)
      setStudentDetail(res)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleOpenQuizModal = async (resultId) => {
    try {
      const res = await apiRequest(`/api/admin/quiz-results/${resultId}`)
      setQuizModalData(res.result)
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

  const handleLoadSampleStudents = async () => {
    setActionLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/admin/load-sample-students', { method: 'POST' })
      setMessage({
        type: 'success',
        text: res.created > 0
          ? `Added ${res.created} showcase student(s) with notes, notebooks, and quiz marks.`
          : 'Showcase sample students are already loaded.',
      })
      await loadOverview()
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
        s.email.toLowerCase().includes(q) ||
        (s.last_update_summary || '').toLowerCase().includes(q)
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
      return (b.last_activity_at || b.created_at || '').localeCompare(a.last_activity_at || a.created_at || '')
    })
    return list
  }, [allStudents, searchTerm, statusFilter, sortBy])

  if (loading && !overview) {
    return <div className="card">Loading Admin Dashboard...</div>
  }

  const stats = overview?.stats || {}
  const spotlights = overview?.spotlights || {}
  const subjectDist = overview?.subject_distribution || []
  const recentActivity = overview?.recent_activity || []
  const recentQuizResults = overview?.recent_quiz_results || []
  const recentUpdates = overview?.recent_updates || []

  const spotlightCards = [
    {
      key: 'top_performer',
      badge: 'Top Quiz Scorer',
      badgeClass: 'badge-success',
      icon: Trophy,
      color: 'var(--success)',
      student: spotlights.top_performer,
      metricLine: (st) => `${st.average_score}% avg • Latest ${st.latest_quiz_marks || `${st.quizzes_attempted} quizzes`}`,
    },
    {
      key: 'needs_attention',
      badge: 'Needs Attention',
      badgeClass: 'badge-warning',
      icon: AlertTriangle,
      color: 'var(--warning)',
      student: spotlights.needs_attention,
      metricLine: (st) => `${st.weak_topics_count} weak topic(s) • ${st.average_score}% avg`,
    },
    {
      key: 'most_active',
      badge: 'Most Active Learner',
      badgeClass: 'badge-primary',
      icon: Activity,
      color: 'var(--primary)',
      student: spotlights.most_active,
      metricLine: (st) => `${st.documents_count} notes • ${st.notebooks_count} notebooks • ${st.total_study_hours}h`,
    },
    {
      key: 'newest_student',
      badge: 'Newest Joined',
      badgeClass: 'badge-neutral',
      icon: UserPlus,
      color: 'var(--accent)',
      student: spotlights.newest_student,
      metricLine: (st) => st.quizzes_attempted === 0 && st.documents_count === 0 ? 'Fresh account (0 activity yet)' : `${st.documents_count} notes • ${st.quizzes_attempted} quizzes`,
    },
  ].filter((c) => c.student)

  const kpis = [
    { label: `Students (${stats.active_students ?? 0} Active)`, value: stats.total_students ?? 0, icon: Users, bg: 'var(--primary-soft)', color: 'var(--primary)' },
    { label: 'Active Subjects', value: stats.subjects_count ?? 0, icon: BookOpen, bg: 'rgba(14,165,233,0.14)', color: 'var(--accent)' },
    { label: 'Student Notes & Notebooks', value: `${stats.total_documents ?? 0} / ${stats.total_notebooks ?? 0}`, icon: FileText, bg: 'var(--success-soft)', color: 'var(--success)' },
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

      {/* Student Detail Spotlights */}
      {spotlightCards.length > 0 && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                <Sparkles size={18} color="var(--primary)" /> Student Detail Spotlights
              </h3>
              <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                Quick highlights across all students — click any card to inspect full quiz marks, uploaded PDFs, and updates.
              </span>
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
            {spotlightCards.map((card) => {
              const Icon = card.icon
              const st = card.student
              return (
                <div
                  key={card.key}
                  onClick={() => handleInspectStudent(st.id)}
                  style={{
                    padding: 13,
                    borderRadius: 12,
                    background: 'var(--surface-alt)',
                    border: selectedStudent === st.id ? '1.5px solid var(--primary)' : '1px solid var(--border)',
                    cursor: 'pointer',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: 8,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                    <span className={`badge ${card.badgeClass}`} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <Icon size={12} /> {card.badge}
                    </span>
                    <span style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>@{st.username}</span>
                  </div>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: '0.96rem' }}>{st.name}</div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 2 }}>
                      {card.metricLine(st)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.74rem', color: 'var(--text-muted)', borderTop: '1px solid var(--border)', paddingTop: 6 }}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 155 }}>
                      {st.last_update_summary}
                    </span>
                    <span style={{ color: 'var(--primary)', fontWeight: 600 }}>Inspect →</span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* All Students Management Table */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <ShieldCheck size={19} color="var(--primary)" /> All Students Details, Quiz Marks &amp; Updates ({filteredStudents.length})
            </h3>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              View every student&apos;s notes, notebooks, quiz marks, study hours, and latest updates. Click the eye icon for complete Q&amp;A marks and files.
            </span>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <div style={{ position: 'relative', minWidth: 200 }}>
              <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
              <input
                className="input"
                style={{ paddingLeft: 32 }}
                placeholder="Search student or activity..."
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
              <option value="newest">Sort: Latest Update</option>
              <option value="name">Sort: Name</option>
              <option value="score">Sort: Highest Score</option>
              <option value="hours">Sort: Study Hours</option>
              <option value="notes">Sort: Notes Count</option>
            </select>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowAddStudent(true)}>
              <UserPlus size={14} /> Add Student
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLoadSampleStudents} disabled={actionLoading}>
              <Sparkles size={14} /> Load Sample Students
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
                  <th>Notes &amp; Notebooks</th>
                  <th>Quiz Marks</th>
                  <th>Hours / Cards / Plans</th>
                  <th>What Was Updated</th>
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
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                        Joined {formatShortDate(st.created_at)}
                      </div>
                    </td>
                    <td>
                      <span className={`badge ${st.is_active ? 'badge-success' : 'badge-danger'}`}>
                        {st.is_active ? 'Active' : 'Suspended'}
                      </span>
                    </td>
                    <td>
                      <div><strong>{st.documents_count}</strong> notes ({st.pdf_count} PDFs)</div>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        {st.notebooks_count} notebooks • {st.topics_studied} topics ({st.weak_topics_count} weak)
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                        <span className={`badge ${st.quizzes_attempted === 0 ? 'badge-neutral' : scoreBadgeClass(st.average_score)}`}>
                          Avg: {st.average_score}%
                        </span>
                        <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                          ({st.quizzes_attempted} quiz{st.quizzes_attempted === 1 ? '' : 'zes'})
                        </span>
                      </div>
                      {st.latest_quiz_marks && (
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 3 }}>
                          Latest: <strong>{st.latest_quiz_marks}</strong> ({st.latest_quiz_score}%)
                        </div>
                      )}
                    </td>
                    <td>
                      <div><strong>{st.total_study_hours}h</strong> study</div>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        {st.flashcards_count} cards • {st.study_plans_count} plans
                      </div>
                    </td>
                    <td style={{ maxWidth: 230 }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 500 }}>{st.last_update_summary}</div>
                      <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>{formatShortDate(st.last_activity_at)}</div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className={`btn btn-sm ${selectedStudent === st.id ? 'btn-primary' : 'btn-secondary'}`}
                          onClick={() => handleInspectStudent(st.id)}
                          title="View Full Student Details & Quiz Marks"
                        >
                          <Eye size={14} /> Details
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

      {/* Selected Student Full Inspector */}
      {selectedStudent && (
        <div className="card" style={{ marginBottom: 20, borderLeft: '4px solid var(--primary)' }}>
          <div className="card-header">
            <div>
              <h3 className="card-title">
                Student Complete Details: {studentDetail?.student?.name || 'Loading...'}
              </h3>
              {studentDetail?.student && (
                <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                  @{studentDetail.student.username} • {studentDetail.student.email} • Goal: {studentDetail.student.daily_study_goal_hours}h/day • Best Score: {studentDetail.student.best_score}%
                </span>
              )}
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setSelectedStudent(null); setStudentDetail(null) }}>
              Close
            </button>
          </div>

          {!studentDetail ? (
            <p style={{ color: 'var(--text-muted)' }}>Loading full student profile, quiz marks, and updates...</p>
          ) : (
            <div>
              {/* 6-Spot Quick Student Profile Summary */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: 10, marginBottom: 14 }}>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Account &amp; Status</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{studentDetail.student.is_active ? 'Active Student' : 'Suspended'}</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Joined {formatShortDate(studentDetail.student.created_at)}</div>
                </div>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Quiz Marks</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>Avg {studentDetail.student.average_score}% • Best {studentDetail.student.best_score}%</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                    {studentDetail.student.latest_quiz_marks ? `Latest: ${studentDetail.student.latest_quiz_marks}` : '0 quizzes attempted'}
                  </div>
                </div>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Uploaded Notes &amp; PDFs</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{studentDetail.student.documents_count} Docs ({studentDetail.student.pdf_count} PDFs)</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{studentDetail.notes.length} saved AI summaries</div>
                </div>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Concept Notebooks</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{studentDetail.concept_notebooks.length} Notebooks</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Adaptive topic guides</div>
                </div>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Study Hours &amp; Plans</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{studentDetail.student.total_study_hours}h Studied</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{studentDetail.study_plans.length} plan(s) • {studentDetail.student.daily_study_goal_hours}h/day goal</div>
                </div>
                <div style={{ padding: 10, borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>Topics &amp; Flashcards</div>
                  <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>{studentDetail.student.topics_studied} Studied ({studentDetail.student.weak_topics_count} weak)</div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{studentDetail.flashcards_summary.total} flashcards saved</div>
                </div>
              </div>

              <div className="tabs" style={{ marginBottom: 14 }}>
                <button type="button" className={`tab-btn ${detailTab === 'quizzes' ? 'active' : ''}`} onClick={() => setDetailTab('quizzes')}>
                  Quiz Marks ({studentDetail.quiz_history.length})
                </button>
                <button type="button" className={`tab-btn ${detailTab === 'notes' ? 'active' : ''}`} onClick={() => setDetailTab('notes')}>
                  Uploaded Notes &amp; PDFs ({studentDetail.documents.length})
                </button>
                <button type="button" className={`tab-btn ${detailTab === 'notebooks' ? 'active' : ''}`} onClick={() => setDetailTab('notebooks')}>
                  Notebooks ({studentDetail.concept_notebooks.length}), Plans ({studentDetail.study_plans.length}) &amp; Cards ({studentDetail.flashcards_summary.total})
                </button>
                <button type="button" className={`tab-btn ${detailTab === 'topics' ? 'active' : ''}`} onClick={() => setDetailTab('topics')}>
                  Updates Timeline ({studentDetail.recent_updates.length}) &amp; Topics ({studentDetail.topics.length})
                </button>
              </div>

              {detailTab === 'quizzes' && (
                studentDetail.quiz_history.length === 0 ? (
                  <p style={{ color: 'var(--text-muted)' }}>This student has not attempted any quizzes yet (0 marks).</p>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {studentDetail.quiz_history.map((q) => {
                      const isExpanded = expandedQuizId === q.id
                      return (
                        <div key={q.id} style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                            <div>
                              <strong>{q.title}</strong>
                              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                                {q.difficulty} • Time: {q.time_spent_seconds}s • Completed {formatShortDate(q.completed_at)}
                              </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <span className={`badge ${scoreBadgeClass(q.score_percent)}`}>
                                {q.correct_answers}/{q.total_questions} Marks ({q.score_percent}%)
                              </span>
                              {q.details?.length > 0 && (
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => setExpandedQuizId(isExpanded ? null : q.id)}
                                >
                                  {isExpanded ? 'Hide Q&A' : 'View Q&A Answers'}
                                </button>
                              )}
                            </div>
                          </div>
                          {isExpanded && q.details?.length > 0 && (
                            <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 6, borderTop: '1px solid var(--border)', paddingTop: 10 }}>
                              {q.details.map((item, idx) => (
                                <div key={idx} style={{ fontSize: '0.82rem', padding: '7px 10px', borderRadius: 8, background: 'var(--surface)', border: '1px solid var(--border)' }}>
                                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                                    <strong>Q{idx + 1}: {item.question_text}</strong>
                                    <span className={`badge ${item.is_correct ? 'badge-success' : 'badge-danger'}`}>
                                      {item.is_correct ? 'Correct' : 'Wrong'}
                                    </span>
                                  </div>
                                  <div style={{ color: 'var(--text-muted)', marginTop: 3 }}>
                                    Student Answer: <strong>{item.user_answer || '(blank)'}</strong> • Correct Answer: <strong>{item.correct_answer}</strong>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )
              )}

              {detailTab === 'notes' && (
                <div className="grid-2">
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>Uploaded / Updated Documents ({studentDetail.documents.length})</h4>
                    {studentDetail.documents.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No PDFs or documents uploaded yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 300, overflowY: 'auto' }}>
                        {studentDetail.documents.map((d) => (
                          <div key={d.id} style={{ padding: 10, borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                            <div style={{ minWidth: 0 }}>
                              <strong>{d.title}</strong>
                              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                {d.subject_name} • {d.page_count}p • {d.word_count} words • {formatShortDate(d.created_at)}
                              </div>
                            </div>
                            <a
                              className="btn btn-secondary btn-sm"
                              href={getDownloadUrl(`/api/admin/documents/${d.id}/file`)}
                              target="_blank"
                              rel="noreferrer"
                            >
                              <ExternalLink size={13} /> Open {d.file_type.toUpperCase()}
                            </a>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>AI Summaries &amp; Saved Notes ({studentDetail.notes.length})</h4>
                    {studentDetail.notes.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No saved summaries or agent notes yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 300, overflowY: 'auto' }}>
                        {studentDetail.notes.map((n) => (
                          <div key={n.id} style={{ padding: 10, borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                            <div>
                              <strong>{n.title}</strong>
                              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                {n.subject_name} • {n.summary_type} • {formatShortDate(n.created_at)}
                              </div>
                            </div>
                            <span className={`badge ${n.is_ai_generated ? 'badge-primary' : 'badge-neutral'}`}>
                              {n.is_ai_generated ? 'AI Note' : 'Manual'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {detailTab === 'notebooks' && (
                <div className="grid-2">
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>Concept Notebooks ({studentDetail.concept_notebooks.length})</h4>
                    {studentDetail.concept_notebooks.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No Concept Notebooks created yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {studentDetail.concept_notebooks.map((nb) => (
                          <div key={nb.id} style={{ padding: 10, borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                            <strong>{nb.title}</strong>
                            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                              {nb.subject_name} • Topic: {nb.topic} • Refinements: {nb.refinements_count} • Updated {formatShortDate(nb.updated_at)}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>
                      Study Plans ({studentDetail.study_plans.length}) &amp; Flashcards ({studentDetail.flashcards_summary.total})
                    </h4>
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
                      <span className="badge badge-primary">Flashcards: {studentDetail.flashcards_summary.total}</span>
                      <span className="badge badge-warning">Difficult: {studentDetail.flashcards_summary.difficult}</span>
                      <span className="badge badge-success">Favorites: {studentDetail.flashcards_summary.favorites}</span>
                    </div>
                    {studentDetail.study_plans.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No study plans generated yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {studentDetail.study_plans.map((pl) => (
                          <div key={pl.id} style={{ padding: 10, borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <div>
                              <strong>{pl.title}</strong>
                              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                                Exam: {pl.exam_date} • {pl.daily_hours}h/day
                              </div>
                            </div>
                            <span className="badge badge-neutral">
                              {pl.completed_tasks}/{pl.total_tasks} tasks
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {detailTab === 'topics' && (
                <div className="grid-2">
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>Recent Updates Timeline ({studentDetail.recent_updates.length})</h4>
                    {studentDetail.recent_updates.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No activity or updates recorded yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 280, overflowY: 'auto' }}>
                        {studentDetail.recent_updates.map((upd) => (
                          <div key={upd.id} style={{ padding: '8px 10px', borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: '0.82rem' }}>
                            <div>
                              <strong>{upd.title}</strong>
                              <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>{upd.subject_name} • {upd.detail}</div>
                            </div>
                            <div style={{ textAlign: 'right', flexShrink: 0 }}>
                              <span className="badge badge-primary">{upd.item_type}</span>
                              <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: 2 }}>{formatShortDate(upd.timestamp)}</div>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div>
                    <h4 style={{ fontSize: '0.95rem', marginBottom: 8 }}>Topic Mastery &amp; Accuracy ({studentDetail.topics.length})</h4>
                    {studentDetail.topics.length === 0 ? (
                      <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No attempted topics yet.</p>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 280, overflowY: 'auto' }}>
                        {studentDetail.topics.map((t) => (
                          <div key={t.id} style={{ padding: '8px 10px', borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem' }}>
                            <span>{t.name}</span>
                            <span className={`badge ${scoreBadgeClass(t.accuracy)}`}>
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
        </div>
      )}

      {/* Platform-Wide Quiz Marks & Student Updates Feed */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">
              <Layers size={18} color="var(--accent)" /> Platform Quiz Marks, Updates &amp; Analytics
            </h3>
            <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
              Live feed across all students showing recent quiz marks, uploaded/updated notes, Concept Notebooks, and study sessions.
            </span>
          </div>
          <div className="tabs" style={{ marginBottom: 0 }}>
            <button type="button" className={`tab-btn ${feedTab === 'quizzes' ? 'active' : ''}`} onClick={() => setFeedTab('quizzes')}>
              Quiz Marks ({recentQuizResults.length})
            </button>
            <button type="button" className={`tab-btn ${feedTab === 'updates' ? 'active' : ''}`} onClick={() => setFeedTab('updates')}>
              Student Updates ({recentUpdates.length})
            </button>
            <button type="button" className={`tab-btn ${feedTab === 'activity' ? 'active' : ''}`} onClick={() => setFeedTab('activity')}>
              Sessions ({recentActivity.length})
            </button>
            <button type="button" className={`tab-btn ${feedTab === 'chart' ? 'active' : ''}`} onClick={() => setFeedTab('chart')}>
              Subject Chart
            </button>
          </div>
        </div>

        {feedTab === 'quizzes' && (
          recentQuizResults.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No students have submitted quizzes yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Quiz Title</th>
                    <th>Difficulty</th>
                    <th>Marks</th>
                    <th>Score %</th>
                    <th>Date</th>
                    <th>Inspect</th>
                  </tr>
                </thead>
                <tbody>
                  {recentQuizResults.map((qr) => (
                    <tr key={qr.result_id}>
                      <td>
                        <strong>{qr.student_name}</strong>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>@{qr.username}</div>
                      </td>
                      <td>{qr.quiz_title}</td>
                      <td><span className="badge badge-neutral">{qr.difficulty}</span></td>
                      <td><strong>{qr.correct_answers} / {qr.total_questions}</strong></td>
                      <td><span className={`badge ${scoreBadgeClass(qr.score_percent)}`}>{qr.score_percent}%</span></td>
                      <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{formatShortDate(qr.completed_at)}</td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleOpenQuizModal(qr.result_id)}>
                            <Eye size={13} /> Answers
                          </button>
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleInspectStudent(qr.student_id, 'quizzes')}>
                            Student
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}

        {feedTab === 'updates' && (
          recentUpdates.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No notes, notebooks, or study updates created yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Update Type</th>
                    <th>Title &amp; Subject</th>
                    <th>Details</th>
                    <th>Updated At</th>
                    <th>Student Profile</th>
                  </tr>
                </thead>
                <tbody>
                  {recentUpdates.map((u) => (
                    <tr key={u.id}>
                      <td>
                        <strong>{u.student_name}</strong>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>@{u.username}</div>
                      </td>
                      <td><span className="badge badge-primary">{u.item_type}</span></td>
                      <td>
                        <strong>{u.title}</strong>
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{u.subject_name}</div>
                      </td>
                      <td style={{ fontSize: '0.82rem' }}>{u.detail}</td>
                      <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{formatShortDate(u.timestamp)}</td>
                      <td>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleInspectStudent(u.student_id)}>
                          <Eye size={13} /> View
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}

        {feedTab === 'activity' && (
          recentActivity.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No recent student study sessions logged yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 280, overflowY: 'auto' }}>
              {recentActivity.map((act) => (
                <div key={act.id} style={{ padding: '8px 10px', borderRadius: 9, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: '0.84rem', fontWeight: 600 }}>
                      {act.student_name} <span style={{ fontWeight: 400, color: 'var(--text-muted)' }}>(@{act.username})</span>
                    </div>
                    <div style={{ fontSize: '0.77rem', color: 'var(--text-muted)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {act.description} • {formatShortDate(act.timestamp)}
                    </div>
                  </div>
                  <span className="badge badge-neutral">{act.duration_minutes}m</span>
                </div>
              ))}
            </div>
          )
        )}

        {feedTab === 'chart' && (
          subjectDist.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No documents stored across students yet.</p>
          ) : (
            <div style={{ width: '100%', height: 240 }}>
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
          )
        )}
      </div>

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

      {quizModalData && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setQuizModalData(null)}>
          <div className="modal-card" style={{ maxWidth: 680, maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <div>
                <h3 style={{ fontSize: '1.05rem', margin: 0 }}>{quizModalData.quiz_title}</h3>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  {quizModalData.student_name} (@{quizModalData.username}) • Marks: {quizModalData.correct_answers}/{quizModalData.total_questions} ({quizModalData.score_percent}%)
                </span>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setQuizModalData(null)}>
                Close
              </button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {(quizModalData.details || []).length === 0 ? (
                <p style={{ color: 'var(--text-muted)' }}>No per-question breakdown recorded for this attempt.</p>
              ) : quizModalData.details.map((item, idx) => (
                <div key={idx} style={{ padding: 10, borderRadius: 8, background: 'var(--surface-alt)', border: '1px solid var(--border)', fontSize: '0.84rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <strong>Q{idx + 1}: {item.question_text}</strong>
                    <span className={`badge ${item.is_correct ? 'badge-success' : 'badge-danger'}`}>
                      {item.is_correct ? 'Correct' : 'Wrong'}
                    </span>
                  </div>
                  <div style={{ marginTop: 4, color: 'var(--text-muted)' }}>
                    Student Answer: <strong>{item.user_answer || '(blank)'}</strong> • Correct Answer: <strong>{item.correct_answer}</strong>
                  </div>
                  {item.explanation && (
                    <div style={{ marginTop: 4, fontSize: '0.78rem', color: 'var(--text-muted)' }}>{item.explanation}</div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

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
