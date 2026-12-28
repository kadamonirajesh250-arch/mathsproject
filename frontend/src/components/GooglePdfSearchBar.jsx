import React, { useState } from 'react'
import { ExternalLink, Globe, Search, Sparkles } from 'lucide-react'
import { apiRequest } from '../api/client'

export default function GooglePdfSearchBar({
  title = 'Need PDFs or Notes for a Subject? Search Google PDF Links',
  subtitle = 'Search any subject or topic to get direct Google PDF download links, or generate study notes right here.',
  onDocumentCreated,
}) {
  const [query, setQuery] = useState('')
  const [subject, setSubject] = useState('')
  const [links, setLinks] = useState([])
  const [searchedFor, setSearchedFor] = useState('')
  const [searching, setSearching] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const handleSearch = async (e) => {
    e.preventDefault()
    const clean = query.trim()
    if (!clean) return
    setSearching(true)
    setError('')
    setNotice('')
    try {
      const res = await apiRequest('/api/notes/search-links', {
        method: 'POST',
        body: JSON.stringify({ topic: clean, subject: subject.trim() }),
      })
      setLinks(res.links || [])
      setSearchedFor(res.topic || clean)
    } catch (err) {
      setError(err.message)
    } finally {
      setSearching(false)
    }
  }

  const handleGeneratePdfHere = async () => {
    const clean = query.trim() || searchedFor
    if (!clean) return
    setGenerating(true)
    setError('')
    setNotice('')
    try {
      const res = await apiRequest('/api/notes/generate-topics-pdf', {
        method: 'POST',
        body: JSON.stringify({
          topics: clean.split(/[,;]+/).map((t) => t.trim()).filter(Boolean),
          title: `${clean} Study Notes`,
          subject_name: subject.trim() || 'General',
          style: 'comprehensive',
        }),
      })
      setNotice(`Generated & stored "${res.title}" in your Notes Library!`)
      if (onDocumentCreated && res.document) {
        onDocumentCreated(res.document)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div
      style={{
        padding: 14,
        borderRadius: 12,
        background: 'var(--surface-alt)',
        border: '1px solid var(--border)',
        marginBottom: 14,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
        <Globe size={16} color="var(--primary)" />
        <strong style={{ fontSize: '0.92rem' }}>{title}</strong>
      </div>
      <p style={{ fontSize: '0.79rem', color: 'var(--text-muted)', margin: '0 0 10px' }}>
        {subtitle}
      </p>

      <form onSubmit={handleSearch} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ position: 'relative', flex: '2 1 200px' }}>
          <Search size={14} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
          <input
            className="input"
            style={{ paddingLeft: 32 }}
            placeholder="Search subject or topic (e.g. Thermodynamics, DBMS, Calculus)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <input
          className="input"
          style={{ flex: '1 1 130px' }}
          placeholder="Subject (optional)"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
        />
        <button type="submit" className="btn btn-primary btn-sm" disabled={searching || !query.trim()}>
          <Search size={14} /> {searching ? 'Finding...' : 'Google PDF Links'}
        </button>
        {onDocumentCreated && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={generating || !(query.trim() || searchedFor)}
            onClick={handleGeneratePdfHere}
            title="Create AI study PDF for this topic and select it for your quiz"
          >
            <Sparkles size={14} /> {generating ? 'Creating...' : 'Auto-Create PDF'}
          </button>
        )}
      </form>

      {error && <div className="alert alert-danger" style={{ marginTop: 10, marginBottom: 0 }}>{error}</div>}
      {notice && <div className="alert alert-success" style={{ marginTop: 10, marginBottom: 0 }}>{notice}</div>}

      {links.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: 8 }}>
            Google PDF Download Links for &ldquo;{searchedFor}&rdquo;
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
            {links.map((lk, idx) => (
              <a
                key={idx}
                href={lk.url}
                target="_blank"
                rel="noreferrer"
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 8,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  textDecoration: 'none',
                  color: 'inherit',
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: '0.82rem', color: 'var(--primary)' }}>{lk.label}</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {lk.query}
                  </div>
                </div>
                <ExternalLink size={14} color="var(--primary)" style={{ flexShrink: 0 }} />
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
