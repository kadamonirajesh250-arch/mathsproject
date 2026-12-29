import React, { useEffect, useState } from 'react'
import {
  BookOpen,
  Sparkles,
  Download,
  Trash2,
  Sliders,
  Lightbulb,
  Globe2,
  Brain,
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  Send,
  CheckSquare,
  RefreshCw,
} from 'lucide-react'
import { apiRequest, getStoredToken } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'

const SIMPLICITY_OPTIONS = [
  { id: 'eli12', label: "Super Simple (ELI12)" },
  { id: 'simple', label: 'Simple & Intuitive' },
  { id: 'standard', label: 'College Standard' },
  { id: 'exam_ready', label: 'Exam Mastery' },
]

const LEARNING_STYLE_OPTIONS = [
  { id: 'analogies', label: 'Everyday Analogies' },
  { id: 'step_by_step', label: 'Step-by-Step Breakdown' },
  { id: 'visual_mental_model', label: 'Visual Mental Models' },
  { id: 'problem_first', label: 'Problem-First Discovery' },
]

const QUICK_ADAPT_CHIPS = [
  'Add more real-world examples so it feels practical',
  'Add more formal theory, principles, and definitions',
  'Simplify this further so a complete beginner understands easily',
  'Add a clearer step-by-step worked example',
  'Highlight exam-focused formulas and common traps',
]

export default function ConceptNotebookPage({ onQuizDocument }) {
  const [notebooks, setNotebooks] = useState([])
  const [documents, setDocuments] = useState([])
  const [subjects, setSubjects] = useState([])
  const [activeNotebook, setActiveNotebook] = useState(() => {
    try {
      const saved = localStorage.getItem('study_buddy_active_notebook')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })

  useEffect(() => {
    try {
      if (activeNotebook) {
        localStorage.setItem('study_buddy_active_notebook', JSON.stringify(activeNotebook))
      } else {
        localStorage.removeItem('study_buddy_active_notebook')
      }
    } catch {
      // Ignore storage quota issues
    }
  }, [activeNotebook])

  // Builder form state
  const [topic, setTopic] = useState('')
  const [title, setTitle] = useState('')
  const [subjectId, setSubjectId] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [realWorldExamples, setRealWorldExamples] = useState(4)
  const [theoryDepth, setTheoryDepth] = useState(3)
  const [simplicityLevel, setSimplicityLevel] = useState('simple')
  const [learningStyle, setLearningStyle] = useState('analogies')
  const [customInstruction, setCustomInstruction] = useState('')

  // Live adaptation state
  const [refineText, setRefineText] = useState('')
  const [revealedHints, setRevealedHints] = useState({})
  const [revealedAnswers, setRevealedAnswers] = useState({})
  const [loading, setLoading] = useState(false)
  const [refining, setRefining] = useState(false)
  const [confirmDeleteNb, setConfirmDeleteNb] = useState(null)
  const [statusMsg, setStatusMsg] = useState({ type: '', text: '' })

  const loadWorkspace = async () => {
    try {
      const [nbRes, docsRes, sylRes] = await Promise.all([
        apiRequest('/api/notebooks'),
        apiRequest('/api/notes/documents'),
        apiRequest('/api/notes/syllabus'),
      ])
      const list = nbRes.notebooks || []
      setNotebooks(list)
      setDocuments(docsRes.documents || [])
      const subjList = sylRes.subjects || []
      setSubjects(subjList)
      if (!subjectId && subjList.length) {
        setSubjectId(String(subjList[0].id))
      }
      if (!activeNotebook && list.length > 0) {
        setActiveNotebook(list[0])
      }
    } catch (err) {
      setStatusMsg({ type: 'danger', text: err.message })
    }
  }

  useEffect(() => {
    loadWorkspace()
  }, [])

  const syncPrefsFromNotebook = (nb) => {
    const p = nb?.preferences || {}
    if (p.real_world_examples) setRealWorldExamples(Number(p.real_world_examples))
    if (p.theory_depth) setTheoryDepth(Number(p.theory_depth))
    if (p.simplicity_level) setSimplicityLevel(p.simplicity_level)
    if (p.learning_style) setLearningStyle(p.learning_style)
  }

  const handleOpenNotebook = async (nbId) => {
    try {
      const res = await apiRequest(`/api/notebooks/${nbId}`)
      setActiveNotebook(res.notebook)
      syncPrefsFromNotebook(res.notebook)
      setRevealedHints({})
      setRevealedAnswers({})
    } catch (err) {
      const localMatch = notebooks.find((n) => n.id === nbId)
      if (localMatch) {
        setActiveNotebook(localMatch)
        syncPrefsFromNotebook(localMatch)
      } else {
        setStatusMsg({ type: 'danger', text: err.message })
      }
    }
  }

  const handleCreateNotebook = async (e) => {
    e.preventDefault()
    if (!topic.trim()) return
    setLoading(true)
    setStatusMsg({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/notebooks/generate', {
        method: 'POST',
        body: JSON.stringify({
          topic: topic.trim(),
          title: title.trim(),
          subject_id: subjectId ? Number(subjectId) : null,
          document_id: documentId ? Number(documentId) : null,
          preferences: {
            real_world_examples: Number(realWorldExamples),
            theory_depth: Number(theoryDepth),
            simplicity_level: simplicityLevel,
            learning_style: learningStyle,
            custom_instruction: customInstruction.trim(),
          },
        }),
      })
      setActiveNotebook(res.notebook)
      setRevealedHints({})
      setRevealedAnswers({})
      setTopic('')
      setTitle('')
      setCustomInstruction('')
      setStatusMsg({
        type: res.ai_error ? 'warning' : 'success',
        text: res.ai_error
          ? `Created "${res.notebook.title}" using Offline Notebook Builder (${res.ai_error}). Tell the agent below to tailor examples or theory anytime!`
          : `Created personalized Concept Notebook "${res.notebook.title}"! Use the feedback bar below to reshape it anytime.`,
      })
      await loadWorkspace()
    } catch (err) {
      setStatusMsg({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handleAdaptNotebook = async (instructionOverride = null) => {
    if (!activeNotebook) return
    const text = (instructionOverride ?? refineText).trim()
    if (!text) return
    setRefining(true)
    setStatusMsg({ type: '', text: '' })
    try {
      const res = await apiRequest(`/api/notebooks/${activeNotebook.id}/refine`, {
        method: 'POST',
        body: JSON.stringify({
          instruction: text,
          topic: activeNotebook.topic,
          title: activeNotebook.title,
          subject_name: activeNotebook.subject_name || 'General',
          sections: activeNotebook.sections || {},
          preferences: {
            real_world_examples: Number(realWorldExamples),
            theory_depth: Number(theoryDepth),
            simplicity_level: simplicityLevel,
            learning_style: learningStyle,
            custom_instruction: text,
          },
        }),
      })
      setActiveNotebook(res.notebook)
      syncPrefsFromNotebook(res.notebook)
      if (!instructionOverride) setRefineText('')
      setRevealedHints({})
      setRevealedAnswers({})
      setStatusMsg({
        type: 'success',
        text: `Notebook adapted: "${text}"`,
      })
      await loadWorkspace()
    } catch (err) {
      setStatusMsg({ type: 'danger', text: err.message })
    } finally {
      setRefining(false)
    }
  }

  const handleDownloadPdf = async () => {
    if (!activeNotebook) return
    try {
      const token = getStoredToken()
      const res = await fetch('/api/notebooks/export-pdf', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          title: activeNotebook.title || `${activeNotebook.topic} — Concept Notebook`,
          topic: activeNotebook.topic || '',
          sections: activeNotebook.sections || {},
        }),
      })
      if (!res.ok) throw new Error('Could not export PDF.')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${(activeNotebook.title || 'concept_notebook').replace(/[^a-zA-Z0-9_-]+/g, '_')}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setStatusMsg({ type: 'danger', text: err.message })
    }
  }

  const handleDeleteNotebook = async (nbId) => {
    try {
      await apiRequest(`/api/notebooks/${nbId}`, { method: 'DELETE' })
      if (activeNotebook?.id === nbId) {
        setActiveNotebook(null)
      }
      await loadWorkspace()
    } catch (err) {
      setStatusMsg({ type: 'danger', text: err.message })
    }
  }

  const sec = activeNotebook?.sections || {}
  const bigPicture = sec.big_picture || {}
  const conceptCards = sec.concept_cards || []
  const walkthrough = sec.worked_walkthrough || {}
  const mistakes = sec.common_mistakes || []
  const quickCheck = sec.quick_check || []
  const cheatSheet = sec.cheat_sheet || []

  return (
    <div>
      {statusMsg.text && (
        <div className={`alert alert-${statusMsg.type || 'info'}`}>{statusMsg.text}</div>
      )}

      <div className="grid-2" style={{ alignItems: 'start', gridTemplateColumns: 'minmax(300px, 380px) 1fr' }}>
        {/* Left Column: Builder + Saved Notebooks */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">
                <BookOpen size={18} color="var(--primary)" /> Create Concept Notebook
              </h3>
            </div>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: 0 }}>
              Build an easy-to-learn interactive notebook tuned to how <strong>you</strong> learn best—more real-world examples, deeper theory, or super-simple explanations.
            </p>

            <form onSubmit={handleCreateNotebook} style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
              <div>
                <label className="field-label">Concept / Topic to Master</label>
                <input
                  className="input"
                  placeholder="e.g. Bayes Theorem, Recursion, Thermodynamics..."
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  required
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                <div>
                  <label className="field-label">Subject</label>
                  <select className="select" value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
                    {subjects.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label">From Stored Note (optional)</label>
                  <select className="select" value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
                    <option value="">Any / General</option>
                    {documents.map((d) => (
                      <option key={d.id} value={d.id}>{d.title}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.82rem', fontWeight: 700 }}>
                  <Sliders size={14} color="var(--primary)" /> Learner Preferences
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', marginBottom: 2 }}>
                    <span>Real-World Examples</span>
                    <strong>{realWorldExamples}/5</strong>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="5"
                    value={realWorldExamples}
                    onChange={(e) => setRealWorldExamples(Number(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', marginBottom: 2 }}>
                    <span>Theory &amp; Formal Depth</span>
                    <strong>{theoryDepth}/5</strong>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="5"
                    value={theoryDepth}
                    onChange={(e) => setTheoryDepth(Number(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                  <div>
                    <label className="field-label">Simplicity</label>
                    <select className="select" value={simplicityLevel} onChange={(e) => setSimplicityLevel(e.target.value)}>
                      {SIMPLICITY_OPTIONS.map((o) => (
                        <option key={o.id} value={o.id}>{o.label}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="field-label">Style</label>
                    <select className="select" value={learningStyle} onChange={(e) => setLearningStyle(e.target.value)}>
                      {LEARNING_STYLE_OPTIONS.map((o) => (
                        <option key={o.id} value={o.id}>{o.label}</option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              <div>
                <label className="field-label">Tell the Agent Your Custom Preference (optional)</label>
                <input
                  className="input"
                  placeholder="e.g. Use cricket/smartphone analogies & focus on intuition..."
                  value={customInstruction}
                  onChange={(e) => setCustomInstruction(e.target.value)}
                />
              </div>

              <div>
                <label className="field-label">Notebook Title (optional)</label>
                <input
                  className="input"
                  placeholder="Auto-named from topic if left empty"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>

              <button type="submit" className="btn btn-primary" disabled={loading}>
                <Sparkles size={16} /> {loading ? 'Crafting Interactive Notebook...' : 'Generate Concept Notebook'}
              </button>
            </form>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">My Concept Notebooks ({notebooks.length})</h3>
            </div>
            {notebooks.length === 0 ? (
              <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', margin: 0 }}>
                No notebooks yet. Create your first personalized notebook above!
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 340, overflowY: 'auto' }}>
                {notebooks.map((nb) => {
                  const selected = activeNotebook?.id === nb.id
                  return (
                    <div
                      key={nb.id}
                      style={{
                        padding: 10,
                        borderRadius: 10,
                        border: `1px solid ${selected ? 'var(--primary)' : 'var(--border)'}`,
                        background: selected ? 'var(--primary-soft)' : 'var(--surface-alt)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: 8,
                        cursor: 'pointer',
                      }}
                      onClick={() => handleOpenNotebook(nb.id)}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: '0.88rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {nb.title}
                        </div>
                        <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                          {nb.subject_name} • Examples {nb.preferences?.real_world_examples || 4}/5 • Theory {nb.preferences?.theory_depth || 3}/5
                        </div>
                      </div>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={(e) => { e.stopPropagation(); setConfirmDeleteNb(nb) }}
                        title="Delete notebook"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: High-Level Interactive Notebook Canvas */}
        <div>
          {!activeNotebook ? (
            <div className="card" style={{ padding: 40, textAlign: 'center' }}>
              <BookOpen size={40} color="var(--primary)" style={{ marginBottom: 12 }} />
              <h3 style={{ marginBottom: 8 }}>Your Adaptive Concept Notebook Canvas</h3>
              <p style={{ color: 'var(--text-muted)', maxWidth: 520, margin: '0 auto' }}>
                Enter any concept on the left, adjust how much real-world context vs. formal theory you want, and StudyBuddy will build a structured interactive notebook that reshapes whenever you give feedback.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {/* Notebook Header & Live Agent Feedback Bar */}
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap', marginBottom: 14 }}>
                  <div>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 6 }}>
                      <span className="badge badge-primary">{activeNotebook.subject_name}</span>
                      <span className="badge badge-success">
                        Examples: {activeNotebook.preferences?.real_world_examples || realWorldExamples}/5
                      </span>
                      <span className="badge badge-neutral">
                        Theory: {activeNotebook.preferences?.theory_depth || theoryDepth}/5
                      </span>
                      <span className="badge badge-neutral">
                        {SIMPLICITY_OPTIONS.find((s) => s.id === activeNotebook.preferences?.simplicity_level)?.label || 'Simple'}
                      </span>
                    </div>
                    <h2 style={{ margin: 0, fontSize: '1.3rem' }}>{activeNotebook.title}</h2>
                  </div>

                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={handleDownloadPdf}
                    >
                      <Download size={14} /> Download PDF
                    </button>
                    {activeNotebook.document_id && onQuizDocument && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => onQuizDocument(activeNotebook.document_id)}
                      >
                        <CheckSquare size={14} /> Quiz Source Notes
                      </button>
                    )}
                  </div>
                </div>

                {/* Live Agent Feedback Bar */}
                <div style={{ padding: 14, borderRadius: 12, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.84rem', fontWeight: 700, marginBottom: 8 }}>
                    <RefreshCw size={14} color="var(--primary)" /> Tell the Agent How to Change This Notebook
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 10 }}>
                    {QUICK_ADAPT_CHIPS.map((chip) => (
                      <button
                        key={chip}
                        type="button"
                        className="btn btn-secondary btn-sm"
                        style={{ fontSize: '0.75rem' }}
                        disabled={refining}
                        onClick={() => handleAdaptNotebook(chip)}
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                  <form
                    onSubmit={(e) => { e.preventDefault(); handleAdaptNotebook() }}
                    style={{ display: 'flex', gap: 8 }}
                  >
                    <input
                      className="input"
                      placeholder='Tell the agent (e.g. "Give more real-world examples from cars", "Add deeper theory")...'
                      value={refineText}
                      onChange={(e) => setRefineText(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary btn-sm" disabled={refining || !refineText.trim()}>
                      <Send size={14} /> {refining ? 'Adapting...' : 'Adapt Notebook'}
                    </button>
                  </form>
                </div>
              </div>

              {/* Big Picture Hero */}
              {bigPicture.headline && (
                <div className="card" style={{ borderLeft: '4px solid var(--primary)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                    <Lightbulb size={18} color="var(--primary)" />
                    <h3 style={{ margin: 0 }}>{bigPicture.headline}</h3>
                  </div>
                  <p style={{ fontSize: '0.95rem', lineHeight: 1.6, marginBottom: 10 }}>{bigPicture.simple_summary}</p>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
                    <div style={{ padding: 10, borderRadius: 10, background: 'var(--primary-soft)' }}>
                      <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--primary)', marginBottom: 3 }}>WHY IT MATTERS</div>
                      <div style={{ fontSize: '0.85rem' }}>{bigPicture.why_it_matters}</div>
                    </div>
                    <div style={{ padding: 10, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                      <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--accent)', marginBottom: 3 }}>MENTAL MODEL</div>
                      <div style={{ fontSize: '0.85rem' }}>{bigPicture.mental_model}</div>
                    </div>
                  </div>
                </div>
              )}

              {/* Concept Breakdown Cards */}
              {conceptCards.map((card, idx) => (
                <div key={idx} className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                    <h3 style={{ margin: 0, fontSize: '1.08rem' }}>
                      {idx + 1}. {card.title}
                    </h3>
                    <span className="badge badge-primary">Concept #{idx + 1}</span>
                  </div>

                  <div style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', marginBottom: 10 }}>
                    <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--primary)', marginBottom: 4 }}>
                      SIMPLE EXPLANATION
                    </div>
                    <div style={{ fontSize: '0.9rem', lineHeight: 1.55 }}>{card.simple_explanation}</div>
                  </div>

                  {card.real_world_examples?.length > 0 && (
                    <div style={{ padding: 12, borderRadius: 10, background: 'var(--success-soft)', marginBottom: 10 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.76rem', fontWeight: 700, color: 'var(--success)', marginBottom: 6 }}>
                        <Globe2 size={14} /> REAL-WORLD EXAMPLES ({card.real_world_examples.length})
                      </div>
                      <ul style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 5 }}>
                        {card.real_world_examples.map((ex, eIdx) => (
                          <li key={eIdx} style={{ fontSize: '0.87rem', lineHeight: 1.5 }}>{ex}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 10 }}>
                    {card.theory_deep_dive && (
                      <div style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.76rem', fontWeight: 700, color: 'var(--accent)', marginBottom: 4 }}>
                          <Brain size={14} /> THEORY &amp; PRINCIPLES
                        </div>
                        <div style={{ fontSize: '0.85rem', lineHeight: 1.5 }}>{card.theory_deep_dive}</div>
                      </div>
                    )}
                    <div style={{ padding: 12, borderRadius: 10, background: 'var(--warning-soft)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                      {card.analogy && (
                        <div>
                          <div style={{ fontSize: '0.74rem', fontWeight: 700, color: 'var(--warning)' }}>ANALOGY</div>
                          <div style={{ fontSize: '0.84rem' }}>{card.analogy}</div>
                        </div>
                      )}
                      {card.key_rule_or_formula && (
                        <div>
                          <div style={{ fontSize: '0.74rem', fontWeight: 700, color: 'var(--primary)' }}>KEY RULE / TAKEAWAY</div>
                          <div style={{ fontSize: '0.84rem', fontWeight: 600 }}>{card.key_rule_or_formula}</div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}

              {/* Worked Walkthrough & Common Mistakes */}
              <div className="grid-2">
                {walkthrough.steps?.length > 0 && (
                  <div className="card">
                    <h3 className="card-title" style={{ marginBottom: 8 }}>
                      <CheckCircle2 size={18} color="var(--success)" /> Step-by-Step Walkthrough
                    </h3>
                    <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: 0 }}>
                      {walkthrough.scenario}
                    </p>
                    <ol style={{ paddingLeft: 18, margin: '0 0 10px', display: 'flex', flexDirection: 'column', gap: 7 }}>
                      {walkthrough.steps.map((st, sIdx) => (
                        <li key={sIdx} style={{ fontSize: '0.86rem', lineHeight: 1.45 }}>{st}</li>
                      ))}
                    </ol>
                    {walkthrough.takeaway && (
                      <div className="alert alert-info" style={{ marginBottom: 0 }}>
                        <strong>Key Takeaway:</strong> {walkthrough.takeaway}
                      </div>
                    )}
                  </div>
                )}

                {mistakes.length > 0 && (
                  <div className="card">
                    <h3 className="card-title" style={{ marginBottom: 10 }}>
                      <AlertCircle size={18} color="var(--danger)" /> Common Mistakes &amp; Fixes
                    </h3>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {mistakes.map((m, mIdx) => (
                        <div key={mIdx} style={{ padding: 10, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                          <div style={{ fontWeight: 600, fontSize: '0.86rem', color: 'var(--danger)' }}>Mistake: {m.mistake}</div>
                          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 3 }}>Why: {m.why_it_happens}</div>
                          <div style={{ fontSize: '0.82rem', color: 'var(--success)', marginTop: 4 }}><strong>Fix:</strong> {m.fix}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Interactive Self-Check + Cheat Sheet */}
              <div className="grid-2">
                {quickCheck.length > 0 && (
                  <div className="card">
                    <h3 className="card-title" style={{ marginBottom: 10 }}>
                      <HelpCircle size={18} color="var(--primary)" /> Interactive Self-Check
                    </h3>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {quickCheck.map((qc, qIdx) => (
                        <div key={qIdx} style={{ padding: 12, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                          <div style={{ fontWeight: 600, fontSize: '0.88rem', marginBottom: 8 }}>
                            Q{qIdx + 1}. {qc.question}
                          </div>
                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setRevealedHints((p) => ({ ...p, [qIdx]: !p[qIdx] }))}
                            >
                              {revealedHints[qIdx] ? 'Hide Hint' : 'Show Hint'}
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => setRevealedAnswers((p) => ({ ...p, [qIdx]: !p[qIdx] }))}
                            >
                              {revealedAnswers[qIdx] ? 'Hide Answer' : 'Reveal Answer'}
                            </button>
                          </div>
                          {revealedHints[qIdx] && qc.hint && (
                            <div style={{ marginTop: 8, fontSize: '0.82rem', color: 'var(--warning)' }}>
                              <strong>Hint:</strong> {qc.hint}
                            </div>
                          )}
                          {revealedAnswers[qIdx] && qc.answer && (
                            <div style={{ marginTop: 8, fontSize: '0.84rem', color: 'var(--success)' }}>
                              <strong>Answer:</strong> {qc.answer}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {cheatSheet.length > 0 && (
                  <div className="card">
                    <h3 className="card-title" style={{ marginBottom: 10 }}>
                      <Sparkles size={18} color="var(--accent)" /> 1-Minute Revision Cheat Sheet
                    </h3>
                    <ul style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 8 }}>
                      {cheatSheet.map((item, cIdx) => (
                        <li key={cIdx} style={{ fontSize: '0.88rem', lineHeight: 1.5 }}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      <ConfirmModal
        open={Boolean(confirmDeleteNb)}
        title="Delete Concept Notebook?"
        message={confirmDeleteNb ? `Delete "${confirmDeleteNb.title}"? This action cannot be undone.` : ''}
        confirmLabel="Delete Notebook"
        onConfirm={async () => {
          if (confirmDeleteNb) {
            await handleDeleteNotebook(confirmDeleteNb.id)
            setConfirmDeleteNb(null)
          }
        }}
        onCancel={() => setConfirmDeleteNb(null)}
      />
    </div>
  )
}
