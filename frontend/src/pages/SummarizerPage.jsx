import React, { useEffect, useState } from 'react'
import { Sparkles, Trash2, BookMarked } from 'lucide-react'
import { apiRequest } from '../api/client'
import MarkdownBlock from '../components/MarkdownBlock'
import ConfirmModal from '../components/ConfirmModal'

const SUMMARY_TYPES = [
  { id: 'one_line', label: 'One-Line Summary' },
  { id: 'short', label: 'Short Summary' },
  { id: 'detailed', label: 'Detailed Summary' },
  { id: 'eli12', label: "Explain Like I'm 12" },
  { id: 'exam_prep', label: 'Exam Preparation Notes' },
  { id: 'definitions', label: 'Important Definitions' },
  { id: 'key_points', label: 'Key Points' },
  { id: 'important_questions', label: 'Important Questions' },
  { id: 'chapter_revision', label: 'Chapter-Wise Revision Notes' },
  { id: 'glossary', label: 'Glossary of Technical Terms' },
  { id: 'mind_map', label: 'Concept Outline / Mind Map' },
]

export default function SummarizerPage({ preselectedDocId }) {
  const [documents, setDocuments] = useState([])
  const [savedNotes, setSavedNotes] = useState([])
  const [docId, setDocId] = useState(preselectedDocId ? String(preselectedDocId) : '')
  const [customText, setCustomText] = useState('')
  const [summaryType, setSummaryType] = useState('detailed')
  const [extraFocus, setExtraFocus] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [warning, setWarning] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)

  const loadData = async () => {
    try {
      const [docsRes, sumRes] = await Promise.all([
        apiRequest('/api/notes/documents'),
        apiRequest('/api/notes/summaries'),
      ])
      const docs = docsRes.documents || []
      setDocuments(docs)
      if (!docId && !preselectedDocId && docs.length > 0) {
        setDocId(String(docs[0].id))
      }
      setSavedNotes(sumRes.notes || [])
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  useEffect(() => {
    if (preselectedDocId) {
      setDocId(String(preselectedDocId))
    }
  }, [preselectedDocId])

  const handleGenerate = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    setWarning('')
    try {
      const res = await apiRequest('/api/notes/summarize', {
        method: 'POST',
        body: JSON.stringify({
          document_id: docId ? Number(docId) : null,
          custom_text: docId ? null : customText,
          summary_type: summaryType,
          extra_focus: extraFocus,
          save_to_notes: true,
        }),
      })
      if (res.ai_error) {
        setWarning(`Gemini API unavailable (${res.ai_error}). Used Offline Note Mode instead.`)
      }
      setResult(res)
      await loadData()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteSummary = async (id) => {
    try {
      await apiRequest(`/api/notes/summaries/${id}`, { method: 'DELETE' })
      await loadData()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div>
      {error && <div className="alert alert-danger">{error}</div>}
      {warning && <div className="alert alert-warning">{warning}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Sparkles size={18} color="var(--primary)" /> AI Notes Summarizer
            </h3>
          </div>

          <form onSubmit={handleGenerate} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <label className="field-label">Select Uploaded Document (or choose Custom Text)</label>
              <select className="select" value={docId} onChange={(e) => setDocId(e.target.value)}>
                <option value="">-- Paste Custom Text Below --</option>
                {documents.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.title} ({d.word_count} words)
                  </option>
                ))}
              </select>
            </div>

            {!docId && (
              <div>
                <label className="field-label">Custom Study Text</label>
                <textarea
                  className="textarea"
                  rows={5}
                  placeholder="Paste study material to summarize..."
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  required
                />
              </div>
            )}

            <div>
              <label className="field-label">Summary Format (11 Academic Modes)</label>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
                {SUMMARY_TYPES.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    className={`btn btn-sm ${summaryType === st.id ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={() => setSummaryType(st.id)}
                  >
                    {st.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="field-label">Optional Focus Topic (e.g. A* admissibility or Bayes rule)</label>
              <input
                className="input"
                placeholder="Leave blank to summarize entire document"
                value={extraFocus}
                onChange={(e) => setExtraFocus(e.target.value)}
              />
            </div>

            <button className="btn btn-primary" type="submit" disabled={loading}>
              <Sparkles size={16} /> {loading ? 'Generating with AI...' : 'Generate Summary'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Generated Output</h3>
            {result && (
              <span className={`badge ${result.ai_provider === 'gemini' ? 'badge-success' : 'badge-warning'}`}>
                {result.ai_provider === 'gemini' ? 'Gemini AI' : 'Offline Note Mode'}
              </span>
            )}
          </div>
          {!result ? (
            <div style={{ color: 'var(--text-muted)', padding: '32px 10px', textAlign: 'center' }}>
              Pick a document and any of the 11 summary styles on the left. Study Buddy uses your uploaded notes as the primary source and clearly flags anything outside your notes.
            </div>
          ) : (
            <div style={{ maxHeight: 520, overflowY: 'auto', paddingRight: 4 }}>
              <div className="badge badge-primary" style={{ marginBottom: 10 }}>
                {result.label} • {result.document_title}
              </div>
              <MarkdownBlock text={result.content} />
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <BookMarked size={18} color="var(--accent)" /> Saved Summaries ({savedNotes.length})
          </h3>
        </div>
        {savedNotes.length === 0 ? (
          <p style={{ color: 'var(--text-muted)' }}>Generated summaries are automatically saved here for revision.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {savedNotes.map((n) => (
              <details key={n.id} style={{ padding: 14, borderRadius: 10, background: 'var(--surface-alt)', border: '1px solid var(--border)' }}>
                <summary style={{ cursor: 'pointer', fontWeight: 600, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span>{n.title}</span>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={(e) => { e.preventDefault(); setConfirmDeleteId(n.id) }}
                  >
                    <Trash2 size={13} />
                  </button>
                </summary>
                <div style={{ marginTop: 12 }}>
                  <MarkdownBlock text={n.content} />
                </div>
              </details>
            ))}
          </div>
        )}
      </div>

      <ConfirmModal
        open={Boolean(confirmDeleteId)}
        title="Delete Saved Summary?"
        message="Remove this AI-generated summary from your saved summaries list?"
        confirmLabel="Delete Summary"
        onConfirm={async () => {
          if (confirmDeleteId) {
            await handleDeleteSummary(confirmDeleteId)
            setConfirmDeleteId(null)
          }
        }}
        onCancel={() => setConfirmDeleteId(null)}
      />
    </div>
  )
}
