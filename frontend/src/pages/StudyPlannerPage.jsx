import React, { useEffect, useMemo, useState } from 'react'
import { CalendarDays, CheckCircle2, RefreshCw, Bell, Trash2, Clock } from 'lucide-react'
import { apiRequest } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'

export default function StudyPlannerPage() {
  const [plans, setPlans] = useState([])
  const [subjects, setSubjects] = useState([])
  const [documents, setDocuments] = useState([])
  const [title, setTitle] = useState('Exam Revision Plan')
  const [examDate, setExamDate] = useState(() => {
    const d = new Date()
    d.setDate(d.getDate() + 10)
    return d.toISOString().slice(0, 10)
  })
  const [selectedSubjects, setSelectedSubjects] = useState([])
  const [customTopicsText, setCustomTopicsText] = useState('')
  const [dailyHours, setDailyHours] = useState(2.5)
  const [sessionMinutes, setSessionMinutes] = useState(45)
  const [preferredTime, setPreferredTime] = useState('Evening (6:00 PM)')
  const [reminders, setReminders] = useState(true)
  const [loading, setLoading] = useState(false)
  const [confirmDeletePlan, setConfirmDeletePlan] = useState(null)
  const [message, setMessage] = useState({ type: '', text: '' })

  const loadData = async () => {
    try {
      const [ctxRes, plansRes] = await Promise.all([
        apiRequest('/api/notes/syllabus'),
        apiRequest('/api/planner/plans'),
      ])
      const subjList = ctxRes.subjects || []
      const docsList = ctxRes.documents || []
      setSubjects(subjList)
      setDocuments(docsList)
      setPlans(plansRes.plans || [])

      setSelectedSubjects((prev) =>
        prev.length > 0 ? prev : subjList.map((s) => s.name)
      )

      if (!customTopicsText.trim()) {
        const extracted = []
        const seen = new Set()
        for (const d of docsList) {
          for (const t of d.topics || []) {
            if (t && !seen.has(t.toLowerCase())) {
              seen.add(t.toLowerCase())
              extracted.push(`${t}|High`)
            }
            if (extracted.length >= 6) break
          }
          if (extracted.length >= 6) break
        }
        if (extracted.length > 0) {
          setCustomTopicsText(extracted.join('\n'))
        } else {
          setCustomTopicsText('Core Concepts Review|High\nPractice Problems|Medium\nFinal Revision|Medium')
        }
      }
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const availableTopics = useMemo(() => {
    const list = []
    const seen = new Set()
    for (const d of documents) {
      if (selectedSubjects.length > 0 && !selectedSubjects.includes(d.subject_name)) continue
      for (const t of d.topics || []) {
        if (t && !seen.has(t.toLowerCase())) {
          seen.add(t.toLowerCase())
          list.push(t)
        }
      }
    }
    return list
  }, [documents, selectedSubjects])

  const toggleSubject = (name) => {
    setSelectedSubjects((prev) =>
      prev.includes(name) ? prev.filter((m) => m !== name) : [...prev, name]
    )
  }

  const addTopicToPlan = (topic) => {
    setCustomTopicsText((prev) => {
      const lines = prev.split('\n').map((l) => l.trim()).filter(Boolean)
      if (lines.some((l) => l.toLowerCase().startsWith(topic.toLowerCase()))) return prev
      return [...lines, `${topic}|High`].join('\n')
    })
  }

  const handleGeneratePlan = async (e) => {
    e.preventDefault()
    setLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const topics = customTopicsText
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const [topic, priority] = line.split('|').map((s) => s.trim())
          return {
            topic,
            priority: ['High', 'Medium', 'Low'].includes(priority) ? priority : 'Medium',
            module: selectedSubjects[0] || 'General',
          }
        })

      await apiRequest('/api/planner/generate', {
        method: 'POST',
        body: JSON.stringify({
          title,
          exam_date: examDate,
          subjects_or_modules: selectedSubjects.length ? selectedSubjects : ['General'],
          topics,
          daily_hours: Number(dailyHours),
          preferences: {
            session_minutes: Number(sessionMinutes),
            preferred_time: preferredTime,
            reminders,
          },
        }),
      })
      setMessage({ type: 'success', text: 'Day-by-day study timetable generated!' })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  const updateTaskStatus = async (planId, taskId, status) => {
    try {
      await apiRequest(`/api/planner/plans/${planId}/tasks/${taskId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleReschedule = async (planId) => {
    try {
      const res = await apiRequest(`/api/planner/plans/${planId}/reschedule`, { method: 'POST' })
      setMessage({
        type: 'info',
        text: `Rescheduled ${res.rescheduled_count} missed/overdue session(s) into upcoming days.`,
      })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleDeletePlan = async (planId) => {
    try {
      await apiRequest(`/api/planner/plans/${planId}`, { method: 'DELETE' })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const requestReminderNotification = async () => {
    if ('Notification' in window) {
      const perm = await Notification.requestPermission()
      if (perm === 'granted') {
        new Notification('Study Buddy Reminder', {
          body: 'Study reminders are enabled for your upcoming planned sessions!',
        })
      }
    }
  }

  const activePlan = plans[0]
  const now = new Date()
  const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  const upcomingTasks = activePlan?.tasks?.filter((t) => t.status === 'pending' && t.date >= todayStr).slice(0, 4) || []

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {reminders && upcomingTasks.length > 0 && (
        <div className="alert alert-info" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Bell size={18} />
            <span>
              <strong>Upcoming Reminder:</strong> Next session is <strong>{upcomingTasks[0].topic}</strong> on {upcomingTasks[0].date} ({upcomingTasks[0].time_slot}).
            </span>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={requestReminderNotification}>
            Test Browser Reminder
          </button>
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <CalendarDays size={18} color="var(--primary)" /> Create Personalized Study Timetable
            </h3>
          </div>
          <form onSubmit={handleGeneratePlan} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <label className="field-label">Plan Title</label>
              <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} required />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <div>
                <label className="field-label">Exam Date</label>
                <input className="input" type="date" value={examDate} onChange={(e) => setExamDate(e.target.value)} required />
              </div>
              <div>
                <label className="field-label">Study Hours / Day</label>
                <input className="input" type="number" step="0.5" min="0.5" max="12" value={dailyHours} onChange={(e) => setDailyHours(e.target.value)} />
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <div>
                <label className="field-label">Session Length (minutes)</label>
                <select className="select" value={sessionMinutes} onChange={(e) => setSessionMinutes(e.target.value)}>
                  <option value={30}>30 minutes</option>
                  <option value={45}>45 minutes</option>
                  <option value={60}>60 minutes</option>
                  <option value={90}>90 minutes</option>
                </select>
              </div>
              <div>
                <label className="field-label">Daily Study Preference</label>
                <select className="select" value={preferredTime} onChange={(e) => setPreferredTime(e.target.value)}>
                  <option value="Morning (8:00 AM)">Morning (8:00 AM)</option>
                  <option value="Afternoon (2:00 PM)">Afternoon (2:00 PM)</option>
                  <option value="Evening (6:00 PM)">Evening (6:00 PM)</option>
                  <option value="Night (9:00 PM)">Night (9:00 PM)</option>
                </select>
              </div>
            </div>

            {documents.length > 0 && (
              <div>
                <label className="field-label">Uploaded PDFs &amp; Stored Notes ({documents.length})</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {documents.map((d) => (
                    <button
                      key={d.id || d.title}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        for (const t of d.topics || []) addTopicToPlan(t)
                      }}
                      title="Add topics from this document to your plan"
                    >
                      + {d.title}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {subjects.length > 0 && (
              <div>
                <label className="field-label">Subjects to Cover</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {subjects.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      className={`btn btn-sm ${selectedSubjects.includes(s.name) ? 'btn-primary' : 'btn-secondary'}`}
                      onClick={() => toggleSubject(s.name)}
                    >
                      {s.name}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {availableTopics.length > 0 && (
              <div>
                <label className="field-label">Quick-Add Topics From Your Stored Notes</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, maxHeight: 95, overflowY: 'auto' }}>
                  {availableTopics.slice(0, 15).map((t) => (
                    <button
                      key={t}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => addTopicToPlan(t)}
                    >
                      + {t}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div>
              <label className="field-label">Topics &amp; Priorities (Topic | High/Medium/Low, one per line)</label>
              <textarea
                className="textarea"
                rows={4}
                value={customTopicsText}
                onChange={(e) => setCustomTopicsText(e.target.value)}
              />
            </div>

            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.88rem' }}>
              <input type="checkbox" checked={reminders} onChange={(e) => setReminders(e.target.checked)} />
              Enable optional session reminders
            </label>

            <button className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? 'Generating Timetable...' : 'Generate Day-by-Day Study Plan'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Clock size={18} color="var(--accent)" /> Plan Summary &amp; Progress
            </h3>
          </div>
          {plans.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No study plan created yet. Fill out your exam date and topics on the left to build a day-by-day schedule.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {plans.map((p) => (
                <div key={p.id} style={{ padding: 14, borderRadius: 12, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, flexWrap: 'wrap', gap: 8 }}>
                    <div>
                      <h4 style={{ fontSize: '1rem' }}>{p.title}</h4>
                      <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                        Exam: {p.exam_date} • {p.daily_hours}h/day
                      </span>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleReschedule(p.id)}>
                        <RefreshCw size={14} /> Reschedule Missed ({p.stats.overdue})
                      </button>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => setConfirmDeletePlan(p)} title="Delete study plan">
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 10, fontSize: '0.82rem', marginBottom: 8 }}>
                    <span className="badge badge-success">Completed: {p.stats.completed}</span>
                    <span className="badge badge-primary">Pending: {p.stats.pending}</span>
                    {p.stats.overdue > 0 && <span className="badge badge-danger">Overdue/Missed: {p.stats.overdue}</span>}
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${p.stats.total ? Math.round((p.stats.completed / p.stats.total) * 100) : 0}%`,
                        background: 'var(--success)',
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {activePlan && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Day-by-Day Timetable: {activePlan.title}</h3>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => handleReschedule(activePlan.id)}>
              <RefreshCw size={14} /> Auto-Reschedule Missed Sessions
            </button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Topic</th>
                  <th>Focus</th>
                  <th>Duration</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {activePlan.tasks.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong>{t.date}</strong>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t.time_slot}</div>
                      {t.rescheduled_from && (
                        <div style={{ fontSize: '0.72rem', color: 'var(--warning)' }}>Moved from {t.rescheduled_from}</div>
                      )}
                    </td>
                    <td>
                      <strong>{t.topic}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>{t.module}</div>
                    </td>
                    <td>{t.session_focus}</td>
                    <td>{t.duration_minutes}m</td>
                    <td>
                      <span className={`badge ${t.priority === 'High' ? 'badge-danger' : t.priority === 'Medium' ? 'badge-warning' : 'badge-neutral'}`}>
                        {t.priority}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${t.status === 'completed' ? 'badge-success' : t.status === 'missed' ? 'badge-danger' : 'badge-primary'}`}>
                        {t.status}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-success btn-sm"
                          onClick={() => updateTaskStatus(activePlan.id, t.id, t.status === 'completed' ? 'pending' : 'completed')}
                        >
                          <CheckCircle2 size={13} /> {t.status === 'completed' ? 'Undo' : 'Done'}
                        </button>
                        {t.status !== 'completed' && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => updateTaskStatus(activePlan.id, t.id, 'missed')}
                          >
                            Missed
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(confirmDeletePlan)}
        title="Delete Study Plan?"
        message={confirmDeletePlan ? `Delete "${confirmDeletePlan.title}" and all its scheduled sessions?` : ''}
        confirmLabel="Delete Plan"
        onConfirm={async () => {
          if (confirmDeletePlan) {
            await handleDeletePlan(confirmDeletePlan.id)
            setConfirmDeletePlan(null)
          }
        }}
        onCancel={() => setConfirmDeletePlan(null)}
      />
    </div>
  )
}
