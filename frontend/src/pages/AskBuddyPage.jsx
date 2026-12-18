import React, { useEffect, useMemo, useState } from 'react'
import { Send, MessageSquare, GraduationCap, Trash2, BookOpen, AlertCircle, CheckCircle2, FileText } from 'lucide-react'
import { apiRequest } from '../api/client'
import MarkdownBlock from '../components/MarkdownBlock'
import ConfirmModal from '../components/ConfirmModal'

export default function AskBuddyPage() {
  const [subTab, setSubTab] = useState('chat') // chat | teach
  const [messages, setMessages] = useState([])
  const [documents, setDocuments] = useState([])
  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [extractedTopics, setExtractedTopics] = useState([])

  const [input, setInput] = useState('')
  const [mode, setMode] = useState('simple') // simple | exam
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [warning, setWarning] = useState('')
  const [confirmClearChat, setConfirmClearChat] = useState(false)

  // Teach Me Mode state
  const [teachTopic, setTeachTopic] = useState('')
  const [teachSession, setTeachSession] = useState(null)
  const [studentExplanation, setStudentExplanation] = useState('')
  const [teachEval, setTeachEval] = useState(null)
  const [teachHistory, setTeachHistory] = useState([])
  const [teachLoading, setTeachLoading] = useState(false)

  const loadChat = async () => {
    try {
      const [histRes, ctxRes, teachRes] = await Promise.all([
        apiRequest('/api/chat/history'),
        apiRequest('/api/notes/syllabus'),
        apiRequest('/api/chat/teach/history'),
      ])
      setMessages(histRes.messages || [])
      const docs = ctxRes.documents || []
      setDocuments(docs)

      const topicNames = []
      const seen = new Set()
      for (const d of docs) {
        for (const t of d.topics || []) {
          if (t && !seen.has(t.toLowerCase())) {
            seen.add(t.toLowerCase())
            topicNames.push(t)
          }
        }
      }
      for (const t of ctxRes.topics || []) {
        if (t.name && !seen.has(t.name.toLowerCase())) {
          seen.add(t.name.toLowerCase())
          topicNames.push(t.name)
        }
      }
      setExtractedTopics(topicNames)
      if (!teachTopic && topicNames.length > 0) {
        setTeachTopic(topicNames[0])
      }
      setTeachHistory(teachRes.sessions || [])
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    loadChat()
  }, [])

  const starterQuestions = useMemo(() => {
    if (extractedTopics.length > 0) {
      return extractedTopics.slice(0, 4).map((t) => `Explain ${t} from my notes.`)
    }
    return [
      'Summarize the main concepts in my uploaded notes.',
      'Explain the key definitions from my latest document.',
      'Give me exam-ready bullet points on my notes.',
    ]
  }, [extractedTopics])

  const toggleDocScope = (id) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    )
  }

  const sendQuestion = async (qText) => {
    const text = (qText ?? input).trim()
    if (!text) return
    setError('')
    setWarning('')
    setLoading(true)
    const optimisticUser = { id: `tmp-${Date.now()}`, role: 'user', mode, message: text, sources: [] }
    setMessages((prev) => [...prev, optimisticUser])
    if (!qText) setInput('')

    try {
      const res = await apiRequest('/api/chat/ask', {
        method: 'POST',
        body: JSON.stringify({
          message: text,
          mode,
          document_ids: selectedDocIds,
        }),
      })
      if (res.reply?.ai_error) {
        setWarning(`Gemini API unavailable (${res.reply.ai_error}). Answered using Offline Note Mode.`)
      }
      setMessages((prev) => [...prev, res.reply])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const clearHistory = async () => {
    try {
      await apiRequest('/api/chat/history', { method: 'DELETE' })
      setMessages([])
    } catch (err) {
      setError(err.message)
    }
  }

  const startTeachMe = async () => {
    if (!teachTopic.trim()) {
      setError('Please enter or select a topic name first.')
      return
    }
    setTeachLoading(true)
    setTeachEval(null)
    setStudentExplanation('')
    setError('')
    setWarning('')
    try {
      const res = await apiRequest('/api/chat/teach/start', {
        method: 'POST',
        body: JSON.stringify({
          topic_name: teachTopic.trim(),
          document_ids: selectedDocIds,
        }),
      })
      if (res.session?.ai_error) {
        setWarning(`Gemini API unavailable (${res.session.ai_error}). Using Offline Note Mode.`)
      }
      setTeachSession(res.session)
    } catch (err) {
      setError(err.message)
    } finally {
      setTeachLoading(false)
    }
  }

  const evaluateTeachMe = async (e) => {
    e.preventDefault()
    if (!teachSession || !studentExplanation.trim()) return
    setTeachLoading(true)
    setError('')
    try {
      const res = await apiRequest('/api/chat/teach/evaluate', {
        method: 'POST',
        body: JSON.stringify({
          teach_session_id: teachSession.id,
          student_explanation: studentExplanation,
        }),
      })
      setTeachEval(res.evaluation)
      const hist = await apiRequest('/api/chat/teach/history')
      setTeachHistory(hist.sessions || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setTeachLoading(false)
    }
  }

  return (
    <div>
      <div className="tabs">
        <button type="button" className={`tab-btn ${subTab === 'chat' ? 'active' : ''}`} onClick={() => setSubTab('chat')}>
          <MessageSquare size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Ask Study Buddy (Notes Q&amp;A)
        </button>
        <button type="button" className={`tab-btn ${subTab === 'teach' ? 'active' : ''}`} onClick={() => setSubTab('teach')}>
          <GraduationCap size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Teach Me Mode (Active Recall)
        </button>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {warning && <div className="alert alert-warning">{warning}</div>}

      {documents.length > 0 && (
        <div className="card" style={{ marginBottom: 16, padding: '12px 16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, flexWrap: 'wrap', gap: 8 }}>
            <span className="field-label" style={{ marginBottom: 0 }}>
              <FileText size={13} style={{ verticalAlign: 'middle', marginRight: 5 }} />
              Notes Scope ({selectedDocIds.length > 0 ? `${selectedDocIds.length} document(s) selected` : 'Searching ALL stored notes'})
            </span>
            {selectedDocIds.length > 0 && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedDocIds([])}>
                Search All Notes
              </button>
            )}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {documents.map((d) => {
              const active = selectedDocIds.includes(d.id)
              return (
                <button
                  key={d.id}
                  type="button"
                  className={`btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => toggleDocScope(d.id)}
                >
                  {d.title}
                </button>
              )
            })}
          </div>
        </div>
      )}

      {subTab === 'chat' ? (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Ask Study Buddy Chatbot</h3>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <button
                type="button"
                className={`btn btn-sm ${mode === 'simple' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setMode('simple')}
              >
                Simple Explanation Mode
              </button>
              <button
                type="button"
                className={`btn btn-sm ${mode === 'exam' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setMode('exam')}
              >
                Exam-Answer Mode
              </button>
              <button type="button" className="btn btn-danger btn-sm" onClick={() => setConfirmClearChat(true)} title="Clear history">
                <Trash2 size={14} /> Clear
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
            {starterQuestions.map((q) => (
              <button
                key={q}
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => sendQuestion(q)}
                disabled={loading}
              >
                {q}
              </button>
            ))}
          </div>

          <div className="chat-messages" style={{ marginBottom: 14 }}>
            {messages.length === 0 ? (
              <div style={{ color: 'var(--text-muted)', textAlign: 'center', padding: '32px 12px' }}>
                Ask any question across any subject! Study Buddy searches your stored notes first, cites the exact document &amp; section used, and clearly alerts you if information goes beyond your notes.
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={`chat-bubble ${m.role}`}>
                  <div style={{ fontSize: '0.73rem', opacity: 0.8, marginBottom: 4, display: 'flex', justifyContent: 'space-between', gap: 10 }}>
                    <span>{m.role === 'user' ? 'You' : 'Study Buddy'}</span>
                    <span>{m.mode === 'exam' ? 'Exam Mode' : 'Simple Mode'}</span>
                  </div>

                  {m.role === 'assistant' ? <MarkdownBlock text={m.message} /> : <div>{m.message}</div>}

                  {m.role === 'assistant' && m.beyond_notes && (
                    <div className="alert alert-warning" style={{ marginTop: 10, marginBottom: 4, padding: '8px 10px', fontSize: '0.8rem' }}>
                      <AlertCircle size={15} />
                      <span>Includes knowledge not directly found in your stored notes.</span>
                    </div>
                  )}

                  {m.role === 'assistant' && m.sources?.length > 0 && (
                    <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--border)' }}>
                      <div style={{ fontSize: '0.76rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: 4, display: 'flex', alignItems: 'center', gap: 5 }}>
                        <BookOpen size={13} /> Sources Used From Your Notes:
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                        {m.sources.map((s, idx) => (
                          <span key={idx} className="badge badge-primary" title={s.snippet}>
                            {s.document_title} → {s.section}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              sendQuestion()
            }}
            style={{ display: 'flex', gap: 10 }}
          >
            <input
              className="input"
              placeholder="Ask Study Buddy a question about any topic in your notes..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={loading}
            />
            <button className="btn btn-primary" type="submit" disabled={loading}>
              <Send size={16} /> {loading ? 'Thinking...' : 'Ask'}
            </button>
          </form>
        </div>
      ) : (
        <div className="grid-2">
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Step 1 &amp; 2: Learn &amp; Explain in Your Own Words</h3>
            </div>

            <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
              <input
                className="input"
                list="teach-topic-suggestions"
                placeholder="Type any topic or choose from your notes..."
                value={teachTopic}
                onChange={(e) => setTeachTopic(e.target.value)}
              />
              <datalist id="teach-topic-suggestions">
                {extractedTopics.map((t) => (
                  <option key={t} value={t} />
                ))}
              </datalist>
              <button type="button" className="btn btn-primary" onClick={startTeachMe} disabled={teachLoading}>
                {teachLoading ? 'Preparing...' : 'Start Teach Me'}
              </button>
            </div>

            {extractedTopics.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
                {extractedTopics.slice(0, 10).map((t) => (
                  <button
                    key={t}
                    type="button"
                    className={`btn btn-sm ${teachTopic === t ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setTeachTopic(t)}
                  >
                    {t}
                  </button>
                ))}
              </div>
            )}

            {teachSession ? (
              <div>
                <div style={{ padding: 14, borderRadius: 12, background: 'var(--surface-alt)', border: '1px solid var(--border)', marginBottom: 14 }}>
                  <div className="badge badge-primary" style={{ marginBottom: 8 }}>Concept: {teachSession.topic_name}</div>
                  <MarkdownBlock text={teachSession.ai_explanation} />
                </div>

                <form onSubmit={evaluateTeachMe} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <label className="field-label">Now explain &ldquo;{teachSession.topic_name}&rdquo; in your own words:</label>
                  <textarea
                    className="textarea"
                    rows={5}
                    placeholder="Write your explanation here as if teaching a friend..."
                    value={studentExplanation}
                    onChange={(e) => setStudentExplanation(e.target.value)}
                    required
                  />
                  <button className="btn btn-success" type="submit" disabled={teachLoading}>
                    <CheckCircle2 size={16} /> {teachLoading ? 'Evaluating...' : 'Evaluate My Explanation'}
                  </button>
                </form>
              </div>
            ) : (
              <p style={{ color: 'var(--text-muted)' }}>
                Pick a topic from your notes (or type any subject topic) and click <strong>Start Teach Me</strong>. Study Buddy will explain the concept, ask you to teach it back, check for missing ideas, and ask a follow-up question.
              </p>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Step 3: AI Feedback &amp; Follow-Up</h3>
            </div>
            {teachEval ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: 12, borderRadius: 10, background: 'var(--primary-soft)' }}>
                  <strong>Understanding Score</strong>
                  <span className="kpi-value" style={{ fontSize: '1.35rem', color: 'var(--primary)' }}>{teachEval.score}%</span>
                </div>
                <div>
                  <div className="field-label">Constructive Feedback</div>
                  <p style={{ margin: 0 }}>{teachEval.feedback}</p>
                </div>
                {teachEval.strengths?.length > 0 && (
                  <div>
                    <div className="field-label">What You Covered Well</div>
                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                      {teachEval.strengths.map((s, i) => <li key={i}>{s}</li>)}
                    </ul>
                  </div>
                )}
                {teachEval.missing_concepts?.length > 0 && (
                  <div className="alert alert-warning" style={{ flexDirection: 'column', marginBottom: 0 }}>
                    <strong>Missing or Incomplete Concepts:</strong>
                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                      {teachEval.missing_concepts.map((m, i) => <li key={i}>{m}</li>)}
                    </ul>
                  </div>
                )}
                {teachEval.follow_up_question && (
                  <div className="alert alert-info" style={{ flexDirection: 'column', marginBottom: 0 }}>
                    <strong>Follow-Up Question:</strong>
                    <span>{teachEval.follow_up_question}</span>
                  </div>
                )}
              </div>
            ) : (
              <p style={{ color: 'var(--text-muted)' }}>Submit your explanation to receive detailed feedback and a follow-up question.</p>
            )}

            {teachHistory.length > 0 && (
              <div style={{ marginTop: 22 }}>
                <h4 style={{ fontSize: '0.92rem', marginBottom: 8 }}>Recent Teach Me Sessions</h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {teachHistory.slice(0, 4).map((h) => (
                    <div key={h.id} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.84rem', padding: 8, borderRadius: 8, background: 'var(--surface-alt)' }}>
                      <span>{h.topic_name}</span>
                      <span className="badge badge-primary">{h.score != null ? `${h.score}%` : h.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={confirmClearChat}
        title="Clear Chat History?"
        message="This will permanently clear all Study Buddy Q&A messages in this conversation."
        confirmLabel="Clear History"
        onConfirm={async () => {
          await clearHistory()
          setConfirmClearChat(false)
        }}
        onCancel={() => setConfirmClearChat(false)}
      />
    </div>
  )
}
