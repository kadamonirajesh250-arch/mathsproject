import React, { useEffect, useMemo, useState } from 'react'
import { Layers, Star, Download, ChevronLeft, ChevronRight, Sparkles, Trash2, RotateCw, Plus } from 'lucide-react'
import { apiRequest, getDownloadUrl } from '../api/client'
import ConfirmModal from '../components/ConfirmModal'
import GooglePdfSearchBar from '../components/GooglePdfSearchBar'

export default function FlashcardsPage({ preselectedDocId = null }) {
  const [cards, setCards] = useState([])
  const [documents, setDocuments] = useState([])
  const [currentIndex, setCurrentIndex] = useState(0)
  const [flipped, setFlipped] = useState(false)

  const [filterMode, setFilterMode] = useState('all') // all | favorites | due
  const [docId, setDocId] = useState(preselectedDocId ? String(preselectedDocId) : '')
  const [topicName, setTopicName] = useState('')
  const [count, setCount] = useState(6)

  const [manualFront, setManualFront] = useState('')
  const [manualBack, setManualBack] = useState('')
  const [manualTopic, setManualTopic] = useState('')
  const [loading, setLoading] = useState(false)
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)
  const [message, setMessage] = useState({ type: '', text: '' })

  const loadData = async () => {
    try {
      const params = new URLSearchParams()
      if (filterMode === 'favorites') params.set('favorites_only', 'true')
      if (filterMode === 'due') params.set('due_only', 'true')

      const [cardsRes, docsRes] = await Promise.all([
        apiRequest(`/api/flashcards?${params.toString()}`),
        apiRequest('/api/notes/documents'),
      ])
      const list = cardsRes.flashcards || []
      const docs = docsRes.documents || []
      setCards(list)
      setCurrentIndex((prev) => (prev >= list.length ? 0 : prev))
      setFlipped(false)
      setDocuments(docs)
      if (!docId && docs.length > 0) {
        setDocId(String(docs[0].id))
      }
      return list
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
      return []
    }
  }

  useEffect(() => {
    loadData()
  }, [filterMode])

  const docTopics = useMemo(() => {
    const selected = docId ? documents.filter((d) => String(d.id) === String(docId)) : documents
    const out = []
    const seen = new Set()
    for (const d of selected) {
      for (const t of d.topics || []) {
        if (t && !seen.has(t.toLowerCase())) {
          seen.add(t.toLowerCase())
          out.push(t)
        }
      }
    }
    return out
  }, [documents, docId])

  const handleGenerate = async (e) => {
    e.preventDefault()
    setLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const chosenDoc = documents.find((d) => String(d.id) === String(docId))
      const effectiveTopic = topicName.trim() || docTopics[0] || chosenDoc?.title || 'Study Concepts'
      const res = await apiRequest('/api/flashcards/generate', {
        method: 'POST',
        body: JSON.stringify({
          document_id: docId ? Number(docId) : null,
          module_name: chosenDoc?.subject_name || 'General',
          topic_name: effectiveTopic,
          count: Number(count),
        }),
      })
      const msgText = res.ai_error
        ? `Gemini API unavailable (${res.ai_error}). Generated ${res.flashcards.length} flashcards in Offline Note Mode.`
        : `Generated ${res.flashcards.length} flashcards for "${effectiveTopic}"!`
      setMessage({ type: res.ai_error ? 'warning' : 'success', text: msgText })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handleManualCreate = async (e) => {
    e.preventDefault()
    try {
      await apiRequest('/api/flashcards', {
        method: 'POST',
        body: JSON.stringify({
          front: manualFront,
          back: manualBack,
          topic_name: manualTopic.trim() || topicName.trim() || 'General',
          module_name: 'General',
          difficulty: 'Medium',
        }),
      })
      setManualFront('')
      setManualBack('')
      setManualTopic('')
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleRate = async (cardId, rating) => {
    try {
      await apiRequest(`/api/flashcards/${cardId}/review`, {
        method: 'POST',
        body: JSON.stringify({ ease_rating: rating }),
      })
      setFlipped(false)
      const updated = await loadData()
      if (updated.length > 1) {
        setCurrentIndex((prev) => (prev + 1) % updated.length)
      } else {
        setCurrentIndex(0)
      }
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleToggleFav = async (cardId) => {
    try {
      await apiRequest(`/api/flashcards/${cardId}/favorite`, { method: 'POST' })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleDelete = async (cardId) => {
    try {
      await apiRequest(`/api/flashcards/${cardId}`, { method: 'DELETE' })
      await loadData()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const activeCard = cards[currentIndex]

  return (
    <div>
      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      <GooglePdfSearchBar
        title="Search Any Subject for Google PDF Notes"
        subtitle="Need reference PDFs before creating flashcards? Search any subject for direct Google PDF download links or auto-create a study PDF."
        onDocumentCreated={async (doc) => {
          await loadData()
          if (doc?.id) setDocId(String(doc.id))
        }}
      />

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <h3 className="card-title">
            <Layers size={18} color="var(--primary)" /> Active Recall Deck ({cards.length} cards)
          </h3>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button type="button" className={`btn btn-sm ${filterMode === 'all' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setFilterMode('all')}>
              All Cards
            </button>
            <button type="button" className={`btn btn-sm ${filterMode === 'due' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setFilterMode('due')}>
              Due / Difficult First
            </button>
            <button type="button" className={`btn btn-sm ${filterMode === 'favorites' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setFilterMode('favorites')}>
              Favorites
            </button>
            <a className="btn btn-secondary btn-sm" href={getDownloadUrl('/api/flashcards/export?format=csv')} download>
              <Download size={14} /> Export CSV
            </a>
            <a className="btn btn-secondary btn-sm" href={getDownloadUrl('/api/flashcards/export?format=json')} download>
              <Download size={14} /> JSON
            </a>
          </div>
        </div>

        {!activeCard ? (
          <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: '24px 0' }}>
            No flashcards match this filter yet. Generate flashcards from your stored notes below!
          </p>
        ) : (
          <div>
            <div className="flashcard-scene">
              <div className={`flashcard-inner ${flipped ? 'flipped' : ''}`} onClick={() => setFlipped(!flipped)}>
                <div className="flashcard-face">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="badge badge-primary">{activeCard.topic_name}</span>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                      <span className="badge badge-neutral">{activeCard.difficulty}</span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={(e) => { e.stopPropagation(); handleToggleFav(activeCard.id) }}
                        title="Toggle favorite"
                      >
                        <Star size={14} fill={activeCard.is_favorite ? '#f59e0b' : 'none'} color={activeCard.is_favorite ? '#f59e0b' : 'currentColor'} />
                      </button>
                    </div>
                  </div>
                  <div style={{ textAlign: 'center', fontSize: '1.2rem', fontWeight: 700, padding: '16px 8px' }}>
                    {activeCard.front}
                  </div>
                  <div style={{ textAlign: 'center', fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
                    <RotateCw size={13} /> Click card to flip &amp; reveal answer
                  </div>
                </div>

                <div className="flashcard-face flashcard-back">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span className="badge badge-success">Answer</span>
                    {activeCard.ease_rating && (
                      <span className="badge badge-warning">Last: {activeCard.ease_rating}</span>
                    )}
                  </div>
                  <div style={{ textAlign: 'center', fontSize: '1.05rem', lineHeight: 1.6, padding: '16px 8px' }}>
                    {activeCard.back}
                  </div>
                  <div style={{ textAlign: 'center', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                    Rate difficulty below to schedule next review
                  </div>
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 14 }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => { setFlipped(false); setCurrentIndex((prev) => (prev - 1 + cards.length) % cards.length) }}
              >
                <ChevronLeft size={16} /> Previous
              </button>
              <span style={{ fontSize: '0.88rem', fontWeight: 600 }}>
                Card {currentIndex + 1} of {cards.length}
              </span>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => { setFlipped(false); setCurrentIndex((prev) => (prev + 1) % cards.length) }}
              >
                Next <ChevronRight size={16} />
              </button>
            </div>

            <div style={{ display: 'flex', justifyContent: 'center', gap: 10, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-danger btn-sm" onClick={() => handleRate(activeCard.id, 'Difficult')}>
                Difficult (Review Soon)
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleRate(activeCard.id, 'Medium')}>
                Medium (3 Days)
              </button>
              <button type="button" className="btn btn-success btn-sm" onClick={() => handleRate(activeCard.id, 'Easy')}>
                Easy (7+ Days)
              </button>
              <button type="button" className="btn btn-danger btn-sm" onClick={() => setConfirmDeleteId(activeCard.id)} title="Delete card">
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Sparkles size={18} color="var(--primary)" /> Generate Flashcards From Stored Notes
            </h3>
          </div>
          <form onSubmit={handleGenerate} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <label className="field-label">Select Stored Notes Document</label>
              <select className="select" value={docId} onChange={(e) => setDocId(e.target.value)}>
                <option value="">All Stored Notes</option>
                {documents.map((d) => (
                  <option key={d.id} value={d.id}>{d.title} ({d.subject_name})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="field-label">Topic (pick from document or type any topic)</label>
              <input
                className="input"
                list="flashcard-topic-suggestions"
                placeholder={docTopics[0] || 'e.g. Photosynthesis, Newtons Laws, BFS...'}
                value={topicName}
                onChange={(e) => setTopicName(e.target.value)}
              />
              <datalist id="flashcard-topic-suggestions">
                {docTopics.map((t) => <option key={t} value={t} />)}
              </datalist>
            </div>
            <div>
              <label className="field-label">Number of Cards</label>
              <input className="input" type="number" min="2" max="15" value={count} onChange={(e) => setCount(e.target.value)} />
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading}>
              <Sparkles size={15} /> {loading ? 'Generating...' : 'Generate Flashcards'}
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Plus size={18} color="var(--accent)" /> Add Custom Flashcard
            </h3>
          </div>
          <form onSubmit={handleManualCreate} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div>
              <label className="field-label">Topic Name</label>
              <input className="input" placeholder="e.g. Thermodynamics, French Revolution..." value={manualTopic} onChange={(e) => setManualTopic(e.target.value)} />
            </div>
            <div>
              <label className="field-label">Front (Question / Term)</label>
              <input className="input" placeholder="e.g. What is the Second Law of Thermodynamics?" value={manualFront} onChange={(e) => setManualFront(e.target.value)} required />
            </div>
            <div>
              <label className="field-label">Back (Answer / Definition)</label>
              <textarea className="textarea" rows={3} placeholder="Total entropy of an isolated system never decreases." value={manualBack} onChange={(e) => setManualBack(e.target.value)} required />
            </div>
            <button className="btn btn-secondary" type="submit">Add Flashcard</button>
          </form>
        </div>
      </div>

      <ConfirmModal
        open={Boolean(confirmDeleteId)}
        title="Delete Flashcard?"
        message="Remove this flashcard from your active recall deck?"
        confirmLabel="Delete Card"
        onConfirm={async () => {
          if (confirmDeleteId) {
            await handleDelete(confirmDeleteId)
            setConfirmDeleteId(null)
          }
        }}
        onCancel={() => setConfirmDeleteId(null)}
      />
    </div>
  )
}
