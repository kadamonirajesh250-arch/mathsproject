import React, { useEffect, useState } from 'react'
import {
  Presentation,
  Plus,
  Copy,
  RefreshCw,
  Download,
  Trash2,
  Power,
  Users,
  Award,
  CheckCircle2,
  Play,
} from 'lucide-react'
import { apiRequest, getDownloadUrl } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'

export default function EducatorQuizPage() {
  const [rooms, setRooms] = useState([])
  const [documents, setDocuments] = useState([])
  const [activeRoomDetail, setActiveRoomDetail] = useState(null)

  // Create class quiz form
  const [title, setTitle] = useState('')
  const [className, setClassName] = useState('')
  const [subjectName, setSubjectName] = useState('General')
  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [topicInput, setTopicInput] = useState('')
  const [difficulty, setDifficulty] = useState('Medium')
  const [questionCount, setQuestionCount] = useState(5)
  const [isTimed, setIsTimed] = useState(true)
  const [timeMins, setTimeMins] = useState(10)
  const [allowRetakes, setAllowRetakes] = useState(true)

  // Optional custom educator questions
  const [customQuestions, setCustomQuestions] = useState([])
  const [cqText, setCqText] = useState('')
  const [cqType, setCqType] = useState('mcq')
  const [cqOptions, setCqOptions] = useState('Option A, Option B, Option C, Option D')
  const [cqAnswer, setCqAnswer] = useState('')

  const [creating, setCreating] = useState(false)
  const [copiedCode, setCopiedCode] = useState('')
  const [confirmDeleteRoom, setConfirmDeleteRoom] = useState(null)
  const [message, setMessage] = useState({ type: '', text: '' })

  const loadAll = async () => {
    try {
      const [roomsRes, docsRes] = await Promise.all([
        apiRequest('/api/educator/rooms'),
        apiRequest('/api/notes/documents'),
      ])
      const list = roomsRes.rooms || []
      setRooms(list)
      setDocuments(docsRes.documents || [])
      if (activeRoomDetail?.room?.id) {
        const stillThere = list.find((r) => r.id === activeRoomDetail.room.id)
        if (stillThere) {
          await openRoom(stillThere.id)
        } else {
          setActiveRoomDetail(null)
        }
      } else if (list.length > 0 && !activeRoomDetail) {
        await openRoom(list[0].id)
      }
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  const openRoom = async (roomId) => {
    try {
      const res = await apiRequest(`/api/educator/rooms/${roomId}`)
      setActiveRoomDetail(res)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const toggleDoc = (id) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    )
  }

  const handleAddCustomQuestion = () => {
    if (!cqText.trim() || !cqAnswer.trim()) return
    const opts =
      cqType === 'mcq'
        ? cqOptions.split(',').map((o) => o.trim()).filter(Boolean)
        : cqType === 'true_false'
        ? ['True', 'False']
        : []
    setCustomQuestions((prev) => [
      ...prev,
      {
        question_text: cqText.trim(),
        question_type: cqType,
        options: opts,
        correct_answer: cqAnswer.trim(),
        topic_name: topicInput.split(',')[0]?.trim() || subjectName,
      },
    ])
    setCqText('')
    setCqAnswer('')
  }

  const handleCreateRoom = async (e) => {
    e.preventDefault()
    if (!title.trim()) return
    setCreating(true)
    setMessage({ type: '', text: '' })
    try {
      const topics = topicInput.split(',').map((t) => t.trim()).filter(Boolean)
      const res = await apiRequest('/api/educator/rooms', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          class_name: className.trim(),
          subject_name: subjectName.trim() || 'General',
          document_ids: selectedDocIds,
          topic_names: topics,
          difficulty,
          question_count: Math.max(Number(questionCount), customQuestions.length || 1),
          question_types: ['mcq', 'true_false'],
          is_timed: isTimed,
          time_limit_seconds: Number(timeMins) * 60,
          allow_retakes: allowRetakes,
          custom_questions: customQuestions,
        }),
      })
      setTitle('')
      setClassName('')
      setTopicInput('')
      setCustomQuestions([])
      setMessage({
        type: 'success',
        text: `Class Quiz "${res.room.title}" is LIVE! Share Join Code ${res.room.join_code} with your class.`,
      })
      await loadAll()
      await openRoom(res.room.id)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setCreating(false)
    }
  }

  const handleToggleActive = async (room) => {
    try {
      await apiRequest(`/api/educator/rooms/${room.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !room.is_active }),
      })
      await openRoom(room.id)
      const r = await apiRequest('/api/educator/rooms')
      setRooms(r.rooms || [])
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleCopyCode = (code) => {
    navigator.clipboard?.writeText(code)
    setCopiedCode(code)
    setTimeout(() => setCopiedCode(''), 2000)
  }

  const handleDeleteRoom = async (roomId) => {
    try {
      await apiRequest(`/api/educator/rooms/${roomId}`, { method: 'DELETE' })
      if (activeRoomDetail?.room?.id === roomId) setActiveRoomDetail(null)
      await loadAll()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type || 'info'}`}>{message.text}</div>}

      <div className="grid-2" style={{ alignItems: 'start', gridTemplateColumns: 'minmax(320px, 410px) 1fr' }}>
        {/* Left: Launch Class Quiz + Existing Rooms */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">
                <Presentation size={18} color="var(--primary)" /> Conduct In-Class Quiz
              </h3>
            </div>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: 0 }}>
              Create a live class quiz from your notes or custom questions, get a 6-character Join Code, and monitor student scores in real time.
            </p>

            <form onSubmit={handleCreateRoom} style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
              <div>
                <label className="field-label">Class Quiz Title</label>
                <input
                  className="input"
                  placeholder="e.g. Week 4 Classical Mechanics Pop Quiz"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                <div>
                  <label className="field-label">Subject</label>
                  <input
                    className="input"
                    placeholder="e.g. Physics"
                    value={subjectName}
                    onChange={(e) => setSubjectName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="field-label">Class / Batch (optional)</label>
                  <input
                    className="input"
                    placeholder="e.g. B.Sc Sec A"
                    value={className}
                    onChange={(e) => setClassName(e.target.value)}
                  />
                </div>
              </div>

              {documents.length > 0 && (
                <div>
                  <label className="field-label">Source Stored Notes / PDFs (optional)</label>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 130, overflowY: 'auto' }}>
                    {documents.map((d) => (
                      <label
                        key={d.id}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 8,
                          padding: '6px 10px',
                          borderRadius: 8,
                          border: `1px solid ${selectedDocIds.includes(d.id) ? 'var(--primary)' : 'var(--border)'}`,
                          background: selectedDocIds.includes(d.id) ? 'var(--primary-soft)' : 'var(--surface-alt)',
                          fontSize: '0.82rem',
                          cursor: 'pointer',
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={selectedDocIds.includes(d.id)}
                          onChange={() => toggleDoc(d.id)}
                        />
                        <span style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{d.title}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <label className="field-label">Topics (comma-separated, optional)</label>
                <input
                  className="input"
                  placeholder="e.g. Newton Laws, Momentum, Torque"
                  value={topicInput}
                  onChange={(e) => setTopicInput(e.target.value)}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                <div>
                  <label className="field-label">Difficulty</label>
                  <select className="select" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                    <option value="Easy">Easy</option>
                    <option value="Medium">Medium</option>
                    <option value="Hard">Hard</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Total Questions</label>
                  <input
                    className="input"
                    type="number"
                    min="1"
                    max="20"
                    value={questionCount}
                    onChange={(e) => setQuestionCount(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', fontSize: '0.82rem' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <input type="checkbox" checked={isTimed} onChange={(e) => setIsTimed(e.target.checked)} />
                  Timed ({timeMins}m)
                </label>
                {isTimed && (
                  <input
                    className="input"
                    style={{ width: 70 }}
                    type="number"
                    min="1"
                    max="90"
                    value={timeMins}
                    onChange={(e) => setTimeMins(e.target.value)}
                  />
                )}
                <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <input type="checkbox" checked={allowRetakes} onChange={(e) => setAllowRetakes(e.target.checked)} />
                  Allow Retakes
                </label>
              </div>

              {/* Custom Educator Question Builder */}
              <div style={{ padding: 10, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 700 }}>
                  Optional: Add Custom Question ({customQuestions.length} added)
                </div>
                <input
                  className="input"
                  placeholder="Question prompt..."
                  value={cqText}
                  onChange={(e) => setCqText(e.target.value)}
                />
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  <select className="select" value={cqType} onChange={(e) => setCqType(e.target.value)}>
                    <option value="mcq">Multiple Choice</option>
                    <option value="true_false">True / False</option>
                    <option value="short_answer">Short Answer</option>
                  </select>
                  <input
                    className="input"
                    placeholder="Correct answer"
                    value={cqAnswer}
                    onChange={(e) => setCqAnswer(e.target.value)}
                  />
                </div>
                {cqType === 'mcq' && (
                  <input
                    className="input"
                    placeholder="Comma-separated options"
                    value={cqOptions}
                    onChange={(e) => setCqOptions(e.target.value)}
                  />
                )}
                <button type="button" className="btn btn-secondary btn-sm" onClick={handleAddCustomQuestion}>
                  <Plus size={14} /> Add Question to Quiz
                </button>
              </div>

              <button type="submit" className="btn btn-primary" disabled={creating}>
                <Play size={16} /> {creating ? 'Launching Class Room...' : 'Launch Class Quiz & Get Code'}
              </button>
            </form>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">My Class Quiz Rooms ({rooms.length})</h3>
            </div>
            {rooms.length === 0 ? (
              <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', margin: 0 }}>
                No class quizzes launched yet.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 300, overflowY: 'auto' }}>
                {rooms.map((r) => (
                  <div
                    key={r.id}
                    onClick={() => openRoom(r.id)}
                    style={{
                      padding: 10,
                      borderRadius: 10,
                      border: `1px solid ${activeRoomDetail?.room?.id === r.id ? 'var(--primary)' : 'var(--border)'}`,
                      background: activeRoomDetail?.room?.id === r.id ? 'var(--primary-soft)' : 'var(--surface-alt)',
                      cursor: 'pointer',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 8,
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: '0.88rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {r.title}
                      </div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                        Code: <strong>{r.join_code}</strong> • {r.submissions_count} submissions • Avg {r.average_score}%
                      </div>
                    </div>
                    <span className={`badge ${r.is_active ? 'badge-success' : 'badge-neutral'}`}>
                      {r.is_active ? 'LIVE' : 'CLOSED'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right: Active Class Room Live Monitor */}
        <div>
          {!activeRoomDetail ? (
            <div className="card" style={{ padding: 36, textAlign: 'center' }}>
              <Users size={38} color="var(--primary)" style={{ marginBottom: 10 }} />
              <h3>Class Quiz Live Monitor</h3>
              <p style={{ color: 'var(--text-muted)' }}>
                Launch a quiz on the left or select an existing room to view the Class Join Code, live student leaderboard, and question accuracy breakdown.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 14 }}>
                  <div>
                    <div style={{ display: 'flex', gap: 6, marginBottom: 4 }}>
                      <span className={`badge ${activeRoomDetail.room.is_active ? 'badge-success' : 'badge-neutral'}`}>
                        {activeRoomDetail.room.is_active ? 'SESSION LIVE' : 'SESSION CLOSED'}
                      </span>
                      <span className="badge badge-primary">{activeRoomDetail.room.subject_name}</span>
                      {activeRoomDetail.room.class_name && (
                        <span className="badge badge-neutral">{activeRoomDetail.room.class_name}</span>
                      )}
                    </div>
                    <h2 style={{ margin: 0 }}>{activeRoomDetail.room.title}</h2>
                  </div>

                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => openRoom(activeRoomDetail.room.id)}
                    >
                      <RefreshCw size={14} /> Refresh
                    </button>
                    <button
                      type="button"
                      className={`btn btn-sm ${activeRoomDetail.room.is_active ? 'btn-danger' : 'btn-success'}`}
                      onClick={() => handleToggleActive(activeRoomDetail.room)}
                    >
                      <Power size={14} /> {activeRoomDetail.room.is_active ? 'Close Quiz' : 'Re-open Quiz'}
                    </button>
                    <a
                      className="btn btn-secondary btn-sm"
                      href={getDownloadUrl(`/api/educator/rooms/${activeRoomDetail.room.id}/export`)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <Download size={14} /> Export CSV
                    </a>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      onClick={() => setConfirmDeleteRoom(activeRoomDetail.room)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>

                {/* Big Class Join Code Banner */}
                <div
                  style={{
                    padding: 16,
                    borderRadius: 12,
                    background: 'var(--primary-soft)',
                    border: '1px solid var(--primary)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: 12,
                  }}
                >
                  <div>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--primary)' }}>
                      SHARE THIS JOIN CODE WITH STUDENTS IN CLASS
                    </div>
                    <div style={{ fontSize: '2rem', fontWeight: 800, letterSpacing: '0.18em', color: 'var(--primary)' }}>
                      {activeRoomDetail.room.join_code}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => handleCopyCode(activeRoomDetail.room.join_code)}
                  >
                    <Copy size={14} /> {copiedCode === activeRoomDetail.room.join_code ? 'Copied!' : 'Copy Code'}
                  </button>
                </div>

                <div className="grid-kpis" style={{ marginTop: 14, marginBottom: 0 }}>
                  <div className="kpi-card">
                    <div className="kpi-icon" style={{ background: 'var(--primary-soft)', color: 'var(--primary)' }}>
                      <Users size={18} />
                    </div>
                    <div>
                      <div className="kpi-value">{activeRoomDetail.room.submissions_count}</div>
                      <div className="kpi-label">Submissions</div>
                    </div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-icon" style={{ background: 'var(--success-soft)', color: 'var(--success)' }}>
                      <Award size={18} />
                    </div>
                    <div>
                      <div className="kpi-value">{activeRoomDetail.room.average_score}%</div>
                      <div className="kpi-label">Class Average</div>
                    </div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-icon" style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}>
                      <CheckCircle2 size={18} />
                    </div>
                    <div>
                      <div className="kpi-value">{activeRoomDetail.room.top_score}%</div>
                      <div className="kpi-label">Highest Score</div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Leaderboard */}
              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 12 }}>
                  Class Leaderboard ({activeRoomDetail.submissions.length})
                </h3>
                {activeRoomDetail.submissions.length === 0 ? (
                  <p style={{ color: 'var(--text-muted)', margin: 0 }}>
                    Waiting for students to join with code <strong>{activeRoomDetail.room.join_code}</strong> and submit answers.
                  </p>
                ) : (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Rank</th>
                          <th>Student</th>
                          <th>Score</th>
                          <th>Correct</th>
                          <th>Time</th>
                          <th>Submitted</th>
                        </tr>
                      </thead>
                      <tbody>
                        {activeRoomDetail.submissions.map((s, idx) => (
                          <tr key={s.id}>
                            <td><strong>#{idx + 1}</strong></td>
                            <td>{s.student_name}</td>
                            <td>
                              <span className={`badge ${s.score_percent >= 75 ? 'badge-success' : s.score_percent >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                                {s.score_percent}%
                              </span>
                            </td>
                            <td>{s.correct_answers}/{s.total_questions}</td>
                            <td>{s.time_spent_seconds}s</td>
                            <td style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                              {s.submitted_at ? new Date(s.submitted_at).toLocaleString() : '-'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Question-by-Question Class Accuracy */}
              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 12 }}>Question-Wise Class Accuracy</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {activeRoomDetail.question_analytics.map((qa, idx) => (
                    <div key={qa.question_id} style={{ padding: 10, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6, gap: 10 }}>
                        <span style={{ fontSize: '0.86rem', fontWeight: 600 }}>Q{idx + 1}. {qa.question_text}</span>
                        <span className="badge badge-neutral">{qa.attempts ? `${qa.accuracy_percent}% (${qa.correct}/${qa.attempts})` : 'No attempts'}</span>
                      </div>
                      <div className="progress-track">
                        <div
                          className="progress-fill"
                          style={{
                            width: `${qa.accuracy_percent}%`,
                            background: qa.accuracy_percent >= 70 ? 'var(--success)' : qa.accuracy_percent >= 40 ? 'var(--warning)' : 'var(--danger)',
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      <ConfirmModal
        open={Boolean(confirmDeleteRoom)}
        title="Delete Class Quiz Room?"
        message={confirmDeleteRoom ? `Delete "${confirmDeleteRoom.title}" (Code: ${confirmDeleteRoom.join_code}) and all student submissions?` : ''}
        confirmLabel="Delete Room"
        onConfirm={async () => {
          if (confirmDeleteRoom) {
            await handleDeleteRoom(confirmDeleteRoom.id)
            setConfirmDeleteRoom(null)
          }
        }}
        onCancel={() => setConfirmDeleteRoom(null)}
      />
    </div>
  )
}
