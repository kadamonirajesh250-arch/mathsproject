import React, { useEffect, useMemo, useState } from 'react'
import { CheckSquare, Clock, Play, CheckCircle2, XCircle, AlertTriangle, FileText, Eye, RotateCcw, History, Users } from 'lucide-react'
import { apiRequest } from '../api/client'
import GooglePdfSearchBar from '../components/GooglePdfSearchBar'

const QUESTION_TYPES = [
  { id: 'mcq', label: 'Multiple Choice' },
  { id: 'true_false', label: 'True / False' },
  { id: 'short_answer', label: 'Short Answer' },
  { id: 'fill_blank', label: 'Fill in the Blanks' },
  { id: 'match_following', label: 'Match the Following' },
]

export default function QuizPracticePage({
  preselectedDocId = null,
  weakTopicsMode = false,
  onResetWeakMode,
  retakeQuizId = null,
  onClearRetake,
  onOpenHistory,
}) {
  const [documents, setDocuments] = useState([])
  const [history, setHistory] = useState([])

  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [selectedTopics, setSelectedTopics] = useState([])
  const [customTopic, setCustomTopic] = useState('')
  const [difficulty, setDifficulty] = useState('Medium')
  const [questionCount, setQuestionCount] = useState(5)
  const [selectedTypes, setSelectedTypes] = useState(['mcq', 'true_false', 'fill_blank'])
  const [isTimed, setIsTimed] = useState(false)
  const [timeLimitMins, setTimeLimitMins] = useState(5)
  const [focusWeak, setFocusWeak] = useState(weakTopicsMode)

  const [activeQuiz, setActiveQuiz] = useState(null)
  const [answers, setAnswers] = useState({})
  const [secondsLeft, setSecondsLeft] = useState(0)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [joinCodeInput, setJoinCodeInput] = useState('')
  const [joiningClass, setJoiningClass] = useState(false)
  const [error, setError] = useState('')
  const [warning, setWarning] = useState('')

  const loadSetup = async () => {
    try {
      const [docsRes, histRes] = await Promise.all([
        apiRequest('/api/notes/documents'),
        apiRequest('/api/quiz/list'),
      ])
      const docs = docsRes.documents || []
      setDocuments(docs)
      setHistory(histRes.history || [])

      setSelectedDocIds((prev) => {
        if (preselectedDocId && docs.some((d) => d.id === Number(preselectedDocId))) {
          return [Number(preselectedDocId)]
        }
        if (prev.length > 0) {
          return prev.filter((id) => docs.some((d) => d.id === id))
        }
        return docs.length > 0 ? docs.slice(0, Math.min(2, docs.length)).map((d) => d.id) : []
      })
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    loadSetup()
  }, [preselectedDocId])

  useEffect(() => {
    if (weakTopicsMode) {
      setFocusWeak(true)
      handleGenerateQuiz(true)
      if (onResetWeakMode) onResetWeakMode()
    }
  }, [weakTopicsMode])

  const startRetakeQuiz = async (quizId) => {
    if (!quizId) return
    setLoading(true)
    setError('')
    setWarning('')
    setResult(null)
    setAnswers({})
    try {
      const res = await apiRequest(`/api/quiz/${quizId}`)
      setActiveQuiz(res.quiz)
      setElapsedSeconds(0)
      setSecondsLeft(res.quiz.is_timed ? res.quiz.time_limit_seconds : 0)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const openHistoryReview = async (resultId) => {
    setLoading(true)
    setError('')
    try {
      const res = await apiRequest(`/api/quiz/results/${resultId}`)
      setActiveQuiz({ id: res.result.quiz_id, title: res.result.title })
      setResult(res.result)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (retakeQuizId) {
      startRetakeQuiz(retakeQuizId)
      if (onClearRetake) onClearRetake()
    }
  }, [retakeQuizId])

  useEffect(() => {
    if (!activeQuiz || result) return
    const timer = setInterval(() => {
      setElapsedSeconds((s) => s + 1)
      if (activeQuiz.is_timed) {
        setSecondsLeft((prev) => (prev <= 1 ? 0 : prev - 1))
      }
    }, 1000)
    return () => clearInterval(timer)
  }, [activeQuiz, result])

  useEffect(() => {
    if (activeQuiz?.is_timed && !result && !loading && secondsLeft === 0 && elapsedSeconds > 0) {
      handleSubmitQuiz()
    }
  }, [secondsLeft, activeQuiz, result, loading, elapsedSeconds])

  // Topics extracted from the currently selected named documents
  const availableTopics = useMemo(() => {
    const chosenDocs =
      selectedDocIds.length > 0
        ? documents.filter((d) => selectedDocIds.includes(d.id))
        : documents
    const topicSet = []
    const seen = new Set()
    for (const d of chosenDocs) {
      for (const t of d.topics || []) {
        const clean = (t || '').trim()
        if (clean && !seen.has(clean.toLowerCase())) {
          seen.add(clean.toLowerCase())
          topicSet.push(clean)
        }
      }
    }
    return topicSet
  }, [documents, selectedDocIds])

  // Keep selectedTopics valid when document selection changes
  useEffect(() => {
    setSelectedTopics((prev) => prev.filter((t) => availableTopics.includes(t)))
  }, [availableTopics])

  const toggleDoc = (docId) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    )
  }

  const toggleTopic = (topic) => {
    setSelectedTopics((prev) =>
      prev.includes(topic) ? prev.filter((t) => t !== topic) : [...prev, topic]
    )
  }

  const toggleType = (id) => {
    setSelectedTypes((prev) => {
      if (prev.includes(id)) {
        return prev.length > 1 ? prev.filter((x) => x !== id) : prev
      }
      return [...prev, id]
    })
  }

  const handleGenerateQuiz = async (overrideWeak = null) => {
    const useWeak = overrideWeak !== null ? overrideWeak : focusWeak
    if (!useWeak && documents.length > 0 && selectedDocIds.length === 0 && !customTopic.trim()) {
      setError('Select at least one stored note document (or enter a custom topic) to generate your quiz.')
      return
    }
    setLoading(true)
    setError('')
    setWarning('')
    setResult(null)
    setAnswers({})
    try {
      const topicsToSend = [...selectedTopics]
      if (customTopic.trim() && !topicsToSend.includes(customTopic.trim())) {
        topicsToSend.push(customTopic.trim())
      }

      const res = await apiRequest('/api/quiz/generate', {
        method: 'POST',
        body: JSON.stringify({
          document_ids: useWeak ? [] : selectedDocIds,
          topic_names: useWeak ? [] : topicsToSend,
          topic_name: useWeak ? '' : (topicsToSend[0] || ''),
          difficulty,
          question_count: Number(questionCount),
          question_types: selectedTypes,
          is_timed: isTimed,
          time_limit_seconds: Number(timeLimitMins) * 60,
          focus_weak_topics: useWeak,
        }),
      })
      if (res.ai_error) {
        setWarning(`Gemini API unavailable (${res.ai_error}). Generated quiz directly from your stored notes in Offline Note Mode.`)
      }
      setActiveQuiz(res.quiz)
      setElapsedSeconds(0)
      setSecondsLeft(res.quiz.is_timed ? res.quiz.time_limit_seconds : 0)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleAnswerChange = (qId, val) => {
    setAnswers((prev) => ({ ...prev, [String(qId)]: val }))
  }

  const handleMatchChange = (qId, leftItem, rightItem) => {
    setAnswers((prev) => ({
      ...prev,
      [String(qId)]: { ...(prev[String(qId)] || {}), [leftItem]: rightItem },
    }))
  }

  const handleJoinClassQuiz = async (e) => {
    e.preventDefault()
    const code = joinCodeInput.trim().toUpperCase()
    if (!code) return
    setJoiningClass(true)
    setError('')
    setWarning('')
    setResult(null)
    setAnswers({})
    try {
      const res = await apiRequest(`/api/educator/join/${encodeURIComponent(code)}`)
      setActiveQuiz({
        id: `class-${res.room.id}`,
        title: `${res.room.title} (Class Code: ${res.room.join_code})`,
        difficulty: res.room.subject_name,
        question_count: res.questions.length,
        is_timed: res.room.is_timed,
        time_limit_seconds: res.room.time_limit_seconds,
        questions: res.questions,
        classJoinCode: res.room.join_code,
        educatorName: res.room.educator_name,
      })
      setElapsedSeconds(0)
      setSecondsLeft(res.room.is_timed ? res.room.time_limit_seconds : 0)
    } catch (err) {
      setError(err.message)
    } finally {
      setJoiningClass(false)
    }
  }

  const handleSubmitQuiz = async () => {
    if (!activeQuiz) return
    setLoading(true)
    try {
      if (activeQuiz.classJoinCode) {
        const res = await apiRequest(`/api/educator/join/${activeQuiz.classJoinCode}/submit`, {
          method: 'POST',
          body: JSON.stringify({
            answers,
            time_spent_seconds: elapsedSeconds,
          }),
        })
        const sub = res.submission
        setResult({
          title: `${sub.room_title} (Class Code: ${sub.join_code})`,
          score_percent: sub.score_percent,
          correct_answers: sub.correct_answers,
          wrong_answers: sub.wrong_answers,
          time_spent_seconds: sub.time_spent_seconds,
          rank: sub.rank,
          total_participants: sub.total_participants,
          details: (sub.details || []).map((d, idx) => ({ ...d, id: d.question_id || idx })),
        })
        return
      }
      const res = await apiRequest(`/api/quiz/${activeQuiz.id}/submit`, {
        method: 'POST',
        body: JSON.stringify({
          answers,
          time_spent_seconds: elapsedSeconds,
        }),
      })
      setResult(res.result)
      await loadSetup()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const formatSec = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

  return (
    <div>
      {error && <div className="alert alert-danger">{error}</div>}
      {warning && <div className="alert alert-warning">{warning}</div>}

      {!activeQuiz ? (
        <div className="grid-2">
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">
                <CheckSquare size={18} color="var(--primary)" /> Configure Quiz From Stored Notes
              </h3>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => handleGenerateQuiz(true)}
                disabled={loading}
              >
                <AlertTriangle size={14} /> Practice My Weak Topics
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <GooglePdfSearchBar
                title="Need a Subject PDF or Study Material? Search Google PDF Links"
                subtitle="Search any subject to get direct Google PDF download links, or click Auto-Create PDF to generate notes for this quiz."
                onDocumentCreated={async (doc) => {
                  await loadSetup()
                  if (doc?.id) {
                    setSelectedDocIds((prev) => (prev.includes(doc.id) ? prev : [doc.id, ...prev]))
                  }
                }}
              />

              {/* Step 1: Select Named Documents */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                  <label className="field-label" style={{ marginBottom: 0 }}>
                    1. Select Stored Notes by Name ({selectedDocIds.length}/{documents.length} selected)
                  </label>
                  {documents.length > 0 && (
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedDocIds(documents.map((d) => d.id))}
                      >
                        Select All
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedDocIds([])}
                      >
                        Clear
                      </button>
                    </div>
                  )}
                </div>

                {documents.length === 0 ? (
                  <div className="alert alert-info" style={{ marginBottom: 0 }}>
                    No stored notes found yet. Upload a PDF, paste notes, or create notes with the AI Agent in <strong>Notes &amp; AI Studio</strong> first!
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 7, maxHeight: 190, overflowY: 'auto', padding: 2 }}>
                    {documents.map((d) => {
                      const checked = selectedDocIds.includes(d.id)
                      return (
                        <label
                          key={d.id}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 10,
                            padding: '9px 12px',
                            borderRadius: 10,
                            border: `1px solid ${checked ? 'var(--primary)' : 'var(--border)'}`,
                            background: checked ? 'var(--primary-soft)' : 'var(--surface-alt)',
                            cursor: 'pointer',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleDoc(d.id)}
                            />
                            <FileText size={15} color={checked ? 'var(--primary)' : 'var(--text-muted)'} />
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontWeight: 600, fontSize: '0.88rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                                {d.title}
                              </div>
                              <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                                {d.subject_name} • {d.topics?.length || 0} topic(s)
                              </div>
                            </div>
                          </div>
                          <span className="badge badge-neutral">{d.file_type.toUpperCase()}</span>
                        </label>
                      )
                    })}
                  </div>
                )}
              </div>

              {/* Step 2: Select Topics Extracted from Selected Notes */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                  <label className="field-label" style={{ marginBottom: 0 }}>
                    2. Select Topics From Selected Notes ({selectedTopics.length > 0 ? `${selectedTopics.length} chosen` : 'All topics in selected notes'})
                  </label>
                  {selectedTopics.length > 0 && (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedTopics([])}>
                      Use All Topics
                    </button>
                  )}
                </div>

                {availableTopics.length > 0 ? (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, maxHeight: 130, overflowY: 'auto', marginBottom: 8 }}>
                    {availableTopics.map((t) => {
                      const active = selectedTopics.includes(t)
                      return (
                        <button
                          key={t}
                          type="button"
                          className={`btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}`}
                          onClick={() => toggleTopic(t)}
                        >
                          {t}
                        </button>
                      )
                    })}
                  </div>
                ) : (
                  <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', margin: '0 0 8px' }}>
                    Select notes above to see their extracted topics, or type a custom topic below.
                  </p>
                )}

                <input
                  className="input"
                  placeholder="Optional: type a specific topic from your notes..."
                  value={customTopic}
                  onChange={(e) => setCustomTopic(e.target.value)}
                />
              </div>

              {/* Step 3: Difficulty, Count, Question Types */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className="field-label">Difficulty</label>
                  <select className="select" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                    <option value="Easy">Easy</option>
                    <option value="Medium">Medium</option>
                    <option value="Hard">Hard</option>
                  </select>
                </div>
                <div>
                  <label className="field-label">Number of Questions</label>
                  <input
                    className="input"
                    type="number"
                    min="2"
                    max="15"
                    value={questionCount}
                    onChange={(e) => setQuestionCount(e.target.value)}
                  />
                </div>
              </div>

              <div>
                <label className="field-label">Question Types</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
                  {QUESTION_TYPES.map((qt) => (
                    <button
                      key={qt.id}
                      type="button"
                      className={`btn btn-sm ${selectedTypes.includes(qt.id) ? 'btn-primary' : 'btn-secondary'}`}
                      onClick={() => toggleType(qt.id)}
                    >
                      {qt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.88rem' }}>
                  <input type="checkbox" checked={isTimed} onChange={(e) => setIsTimed(e.target.checked)} />
                  Timed Practice Exam
                </label>
                {isTimed && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>Minutes:</span>
                    <input
                      className="input"
                      style={{ width: 80 }}
                      type="number"
                      min="1"
                      max="60"
                      value={timeLimitMins}
                      onChange={(e) => setTimeLimitMins(e.target.value)}
                    />
                  </div>
                )}
              </div>

              <button type="button" className="btn btn-primary" onClick={() => handleGenerateQuiz(false)} disabled={loading}>
                <Play size={16} /> {loading ? 'Generating Quiz From Notes...' : 'Start Practice Quiz'}
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">
                  <Users size={18} color="var(--primary)" /> Join Educator&apos;s Live Class Quiz
                </h3>
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: 0 }}>
                Have a Class Join Code from your educator? Enter it here to take the live class quiz and submit your score to the class leaderboard.
              </p>
              <form onSubmit={handleJoinClassQuiz} style={{ display: 'flex', gap: 8 }}>
                <input
                  className="input"
                  placeholder="Enter Class Code (e.g. AB12CD)"
                  value={joinCodeInput}
                  onChange={(e) => setJoinCodeInput(e.target.value.toUpperCase())}
                  style={{ textTransform: 'uppercase', letterSpacing: '0.08em', fontWeight: 600 }}
                  required
                />
                <button type="submit" className="btn btn-primary btn-sm" disabled={joiningClass || !joinCodeInput.trim()}>
                  <Play size={14} /> {joiningClass ? 'Joining...' : 'Join Class'}
                </button>
              </form>
            </div>

            <div className="card">
              <div className="card-header">
                <h3 className="card-title">
                  <History size={18} color="var(--accent)" /> Recent Quiz History ({history.length})
                </h3>
                {onOpenHistory && (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenHistory}>
                    View Full History
                  </button>
                )}
              </div>
              {history.length === 0 ? (
                <p style={{ color: 'var(--text-muted)' }}>Your completed quizzes, scores, and timings will appear here.</p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 460, overflowY: 'auto' }}>
                  {history.slice(0, 10).map((h) => (
                    <div key={h.result_id} style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: '0.92rem' }}>{h.title}</div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                          {h.correct_answers}/{h.total_questions} correct • {Math.round(h.time_spent_seconds)}s
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                        <span className={`badge ${h.score_percent >= 75 ? 'badge-success' : h.score_percent >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                          {h.score_percent}%
                        </span>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => openHistoryReview(h.result_id)}
                          title="Review answers"
                        >
                          <Eye size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => startRetakeQuiz(h.quiz_id)}
                          title="Retake quiz"
                        >
                          <RotateCcw size={13} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      ) : !result ? (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">{activeQuiz.title}</h3>
              <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                {activeQuiz.question_count} questions • Difficulty: {activeQuiz.difficulty}
              </span>
            </div>
            <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              {activeQuiz.is_timed ? (
                <span className={`badge ${secondsLeft < 60 ? 'badge-danger' : 'badge-warning'}`}>
                  <Clock size={14} /> Time Left: {formatSec(secondsLeft)}
                </span>
              ) : (
                <span className="badge badge-neutral">
                  <Clock size={14} /> Elapsed: {formatSec(elapsedSeconds)}
                </span>
              )}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveQuiz(null)}>
                Cancel
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            {activeQuiz.questions.map((q, idx) => (
              <div key={q.id} style={{ padding: 16, borderRadius: 12, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  <span className="badge badge-primary">Q{idx + 1} • {q.topic_name}</span>
                  <span className="badge badge-neutral">{q.question_type.replace('_', ' ')}</span>
                </div>
                <p style={{ fontWeight: 600, marginTop: 4, marginBottom: 12 }}>{q.question_text}</p>

                {(q.question_type === 'mcq' || q.question_type === 'true_false') && Array.isArray(q.options) && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {q.options.map((opt) => (
                      <label
                        key={opt}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 10,
                          padding: '10px 12px',
                          borderRadius: 9,
                          border: `1px solid ${answers[String(q.id)] === opt ? 'var(--primary)' : 'var(--border)'}`,
                          background: answers[String(q.id)] === opt ? 'var(--primary-soft)' : 'var(--surface)',
                          cursor: 'pointer',
                        }}
                      >
                        <input
                          type="radio"
                          name={`q-${q.id}`}
                          checked={answers[String(q.id)] === opt}
                          onChange={() => handleAnswerChange(q.id, opt)}
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                )}

                {(q.question_type === 'fill_blank' || q.question_type === 'short_answer') && (
                  <input
                    className="input"
                    placeholder="Type your answer here..."
                    value={answers[String(q.id)] || ''}
                    onChange={(e) => handleAnswerChange(q.id, e.target.value)}
                  />
                )}

                {q.question_type === 'match_following' && q.options?.left && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {q.options.left.map((leftItem) => (
                      <div key={leftItem} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, alignItems: 'center' }}>
                        <div style={{ fontWeight: 500, padding: '8px 10px', background: 'var(--surface)', borderRadius: 8, border: '1px solid var(--border)' }}>
                          {leftItem}
                        </div>
                        <select
                          className="select"
                          value={answers[String(q.id)]?.[leftItem] || ''}
                          onChange={(e) => handleMatchChange(q.id, leftItem, e.target.value)}
                        >
                          <option value="">-- Select match --</option>
                          {(q.options.right || []).map((rOpt) => (
                            <option key={rOpt} value={rOpt}>{rOpt}</option>
                          ))}
                        </select>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div style={{ marginTop: 20, display: 'flex', justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-primary" onClick={handleSubmitQuiz} disabled={loading}>
              {loading ? 'Grading...' : 'Submit Quiz & View Score'}
            </button>
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Quiz Results: {result.title}</h3>
              <span style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                Completed in {result.time_spent_seconds}s •{' '}
                {result.rank
                  ? `Submitted to Class Leaderboard — Rank #${result.rank} of ${result.total_participants}`
                  : 'Adaptive mastery & spaced repetition updated!'}
              </span>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => { setActiveQuiz(null); setResult(null) }}>
              Take Another Quiz
            </button>
          </div>

          <div className="grid-kpis" style={{ marginBottom: 20 }}>
            <div className="kpi-card">
              <div>
                <div className="kpi-value" style={{ color: 'var(--primary)' }}>{result.score_percent}%</div>
                <div className="kpi-label">Final Score</div>
              </div>
            </div>
            <div className="kpi-card">
              <div>
                <div className="kpi-value" style={{ color: 'var(--success)' }}>{result.correct_answers}</div>
                <div className="kpi-label">Correct Answers</div>
              </div>
            </div>
            <div className="kpi-card">
              <div>
                <div className="kpi-value" style={{ color: 'var(--danger)' }}>{result.wrong_answers}</div>
                <div className="kpi-label">Incorrect Answers</div>
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {result.details.map((d, idx) => (
              <div
                key={d.id}
                style={{
                  padding: 14,
                  borderRadius: 12,
                  background: d.is_correct ? 'var(--success-soft)' : 'var(--danger-soft)',
                  border: `1px solid ${d.is_correct ? 'rgba(16,185,129,0.3)' : 'rgba(239,68,68,0.3)'}`,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, marginBottom: 6 }}>
                  {d.is_correct ? <CheckCircle2 size={18} color="var(--success)" /> : <XCircle size={18} color="var(--danger)" />}
                  <span>Q{idx + 1}: {d.question_text}</span>
                </div>
                <div style={{ fontSize: '0.86rem', marginBottom: 4 }}>
                  <strong>Your answer:</strong> {typeof d.user_answer === 'object' ? JSON.stringify(d.user_answer) : (d.user_answer || '(No answer)')}
                </div>
                <div style={{ fontSize: '0.86rem', marginBottom: 4 }}>
                  <strong>Correct answer:</strong> {typeof d.correct_answer === 'object' ? JSON.stringify(d.correct_answer) : d.correct_answer}
                </div>
                <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                  <strong>Explanation:</strong> {d.explanation}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
