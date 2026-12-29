import React, { useEffect, useRef, useState } from 'react'
import {
  Upload,
  FileText,
  Trash2,
  Search,
  Eye,
  Plus,
  Sparkles,
  Download,
  ExternalLink,
  Bot,
  Edit3,
  Check,
  X,
  CheckSquare,
  Globe,
  RefreshCw,
} from 'lucide-react'
import { apiRequest, fetchDocumentBlobUrl, getDownloadUrl } from '../api/client'
import MarkdownBlock from '../components/MarkdownBlock'
import ConfirmModal from '../components/ConfirmModal'
import SummarizerPage from './SummarizerPage'

export default function NotesLibraryPage({
  activeSubTab = 'library',
  onChangeSubTab,
  preselectedDocId,
  onSelectDocForSummarizer,
  onQuizDocument,
}) {
  const [documents, setDocuments] = useState([])
  const [subjects, setSubjects] = useState([])
  const [subjectSuggestions, setSubjectSuggestions] = useState([])
  const [noteStyles, setNoteStyles] = useState([])

  const [searchQuery, setSearchQuery] = useState('')
  const [filterSubjectId, setFilterSubjectId] = useState('')
  const [selectedDoc, setSelectedDoc] = useState(null)
  const [showPdfPreview, setShowPdfPreview] = useState(false)
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState('')
  const fileInputRef = useRef(null)

  // Inline rename state
  const [renamingId, setRenamingId] = useState(null)
  const [renameValue, setRenameValue] = useState('')

  // Update / Replace PDF modal state
  const [editingDoc, setEditingDoc] = useState(null)
  const [editTitle, setEditTitle] = useState('')
  const [editSubjectId, setEditSubjectId] = useState('')
  const [editModuleName, setEditModuleName] = useState('')
  const [editFile, setEditFile] = useState(null)
  const [updatingDoc, setUpdatingDoc] = useState(false)

  // Upload / Paste state
  const [uploadMode, setUploadMode] = useState('file') // file | paste
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [subjectId, setSubjectId] = useState('')
  const [categoryTag, setCategoryTag] = useState('')
  const [pasteContent, setPasteContent] = useState('')
  const [newSubject, setNewSubject] = useState('')

  // Topic Search (Google Download Links ONLY)
  const [linkTopic, setLinkTopic] = useState('')
  const [linkSubject, setLinkSubject] = useState('')
  const [googleLinks, setGoogleLinks] = useState([])
  const [linksSearchedTopic, setLinksSearchedTopic] = useState('')
  const [searchingLinks, setSearchingLinks] = useState(false)

  // Topic-to-PDF Generator & AI Note Creator
  const [agentTopicInput, setAgentTopicInput] = useState('')
  const [agentTopicsList, setAgentTopicsList] = useState([])
  const [agentTitle, setAgentTitle] = useState('')
  const [agentSubjectName, setAgentSubjectName] = useState('General')
  const [agentStyle, setAgentStyle] = useState('comprehensive')
  const [agentInstructions, setAgentInstructions] = useState('')
  const [agentPreview, setAgentPreview] = useState(null)
  const [agentLoading, setAgentLoading] = useState(false)

  const [loading, setLoading] = useState(false)
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState(null)
  const [message, setMessage] = useState({ type: '', text: '' })

  const fetchAll = async (overrideFilters = null) => {
    try {
      const qVal = overrideFilters ? overrideFilters.q : searchQuery
      const subjVal = overrideFilters ? overrideFilters.subjectId : filterSubjectId
      const params = new URLSearchParams()
      if (qVal.trim()) params.set('q', qVal.trim())
      if (subjVal) params.set('subject_id', subjVal)

      const [ctxRes, docsRes] = await Promise.all([
        apiRequest('/api/notes/syllabus'),
        apiRequest(`/api/notes/documents?${params.toString()}`),
      ])
      const subjList = ctxRes.subjects || []
      setSubjects(subjList)
      setSubjectSuggestions(ctxRes.subject_suggestions || [])
      setNoteStyles(ctxRes.note_styles || [])
      if (!subjectId && subjList.length) {
        setSubjectId(String(subjList[0].id))
      }
      setDocuments(docsRes.documents || [])
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const revealStoredDocument = async (doc) => {
    const clearSearch = Boolean(searchQuery.trim())
    const clearSubject = Boolean(filterSubjectId && String(doc?.subject_id) !== String(filterSubjectId))
    if (clearSearch) setSearchQuery('')
    if (clearSubject) setFilterSubjectId('')
    await fetchAll({
      q: clearSearch ? '' : searchQuery,
      subjectId: clearSubject ? '' : filterSubjectId,
    })
    if (doc?.id) {
      await handleViewDoc(doc.id, doc.file_type === 'pdf')
    }
  }

  useEffect(() => {
    fetchAll()
  }, [searchQuery, filterSubjectId])

  const handleUploadFile = async (e) => {
    e.preventDefault()
    if (!file) {
      setMessage({ type: 'warning', text: 'Please select a PDF or TXT file first.' })
      return
    }
    const chosenTitle = title.trim() || file.name.replace(/\.[^/.]+$/, '')
    setLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('title', chosenTitle)
      if (subjectId) form.append('subject_id', subjectId)
      form.append('module_name', categoryTag.trim() || 'General')

      const res = await apiRequest('/api/notes/upload', { method: 'POST', body: form })
      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      setTitle('')
      setCategoryTag('')
      setMessage({
        type: 'success',
        text: `Stored "${res.document.title}"! Extracted ${res.document.topics?.length || 0} topic(s) now accessible across Quizzes, Flashcards, Chat & Planner.`,
      })
      await revealStoredDocument(res.document)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handlePasteNotes = async (e) => {
    e.preventDefault()
    setLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/notes/paste', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          content: pasteContent,
          subject_id: subjectId ? Number(subjectId) : null,
          module_name: categoryTag.trim() || 'General',
        }),
      })
      setTitle('')
      setPasteContent('')
      setCategoryTag('')
      setMessage({
        type: 'success',
        text: `Stored "${res.document.title}"! Extracted ${res.document.topics?.length || 0} topic(s) accessible across the entire site.`,
      })
      await revealStoredDocument(res.document)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setLoading(false)
    }
  }

  const handleDelete = async (docId) => {
    try {
      await apiRequest(`/api/notes/documents/${docId}`, { method: 'DELETE' })
      if (selectedDoc?.id === docId) setSelectedDoc(null)
      await fetchAll()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleViewDoc = async (docId, preferPdfPreview = false) => {
    try {
      const res = await apiRequest(`/api/notes/documents/${docId}`)
      const doc = res.document
      setSelectedDoc(doc)
      const wantsPdf = Boolean(preferPdfPreview && doc?.file_type === 'pdf')
      setShowPdfPreview(wantsPdf)
      if (pdfPreviewUrl) {
        URL.revokeObjectURL(pdfPreviewUrl)
        setPdfPreviewUrl('')
      }
      if (wantsPdf && doc?.id) {
        try {
          const blobUrl = await fetchDocumentBlobUrl(doc.id)
          setPdfPreviewUrl(blobUrl)
        } catch {
          setPdfPreviewUrl(getDownloadUrl(`/api/notes/documents/${doc.id}/file`))
        }
      }
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const openUpdateDocModal = (doc) => {
    setEditingDoc(doc)
    setEditTitle(doc.title || '')
    setEditSubjectId(String(doc.subject_id || ''))
    setEditModuleName(doc.module_name || 'General')
    setEditFile(null)
  }

  const handleUpdateDocument = async (e) => {
    e.preventDefault()
    if (!editingDoc) return
    setUpdatingDoc(true)
    setMessage({ type: '', text: '' })
    try {
      let updatedDoc
      if (editFile) {
        const form = new FormData()
        form.append('file', editFile)
        form.append('title', editTitle.trim() || editingDoc.title)
        if (editSubjectId) form.append('subject_id', editSubjectId)
        form.append('module_name', editModuleName.trim() || 'General')
        const res = await apiRequest(`/api/notes/documents/${editingDoc.id}/replace`, {
          method: 'POST',
          body: form,
        })
        updatedDoc = res.document
      } else {
        const res = await apiRequest(`/api/notes/documents/${editingDoc.id}`, {
          method: 'PATCH',
          body: JSON.stringify({
            title: editTitle.trim() || editingDoc.title,
            subject_id: editSubjectId ? Number(editSubjectId) : undefined,
            module_name: editModuleName.trim() || 'General',
          }),
        })
        updatedDoc = res.document
      }
      setEditingDoc(null)
      setEditFile(null)
      setMessage({
        type: 'success',
        text: `Updated "${updatedDoc.title}"! Changes and extracted topics are now live across the workspace.`,
      })
      await revealStoredDocument(updatedDoc)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setUpdatingDoc(false)
    }
  }

  const handleSaveRename = async (docId) => {
    if (!renameValue.trim()) return
    try {
      const res = await apiRequest(`/api/notes/documents/${docId}`, {
        method: 'PATCH',
        body: JSON.stringify({ title: renameValue.trim() }),
      })
      if (selectedDoc?.id === docId) {
        setSelectedDoc((prev) => ({ ...prev, title: res.document.title }))
      }
      setRenamingId(null)
      setRenameValue('')
      await fetchAll()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleCreateSubject = async (nameOverride = '') => {
    const clean = (nameOverride || newSubject).trim()
    if (!clean) return
    try {
      const res = await apiRequest('/api/notes/subjects', {
        method: 'POST',
        body: JSON.stringify({ name: clean }),
      })
      if (!nameOverride) setNewSubject('')
      setSubjectId(String(res.id))
      await fetchAll()
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    }
  }

  const handleSearchGoogleLinks = async (e) => {
    e.preventDefault()
    if (!linkTopic.trim()) return
    setSearchingLinks(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/notes/search-links', {
        method: 'POST',
        body: JSON.stringify({ topic: linkTopic.trim(), subject: linkSubject.trim() }),
      })
      setGoogleLinks(res.links || [])
      setLinksSearchedTopic(res.topic)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setSearchingLinks(false)
    }
  }

  const addAgentTopic = (rawVal) => {
    const parts = (rawVal ?? agentTopicInput)
      .split(/[\n,;]+/)
      .map((s) => s.trim())
      .filter(Boolean)
    if (!parts.length) return
    setAgentTopicsList((prev) => {
      const seen = new Set(prev.map((x) => x.toLowerCase()))
      const next = [...prev]
      for (const p of parts) {
        if (!seen.has(p.toLowerCase())) {
          seen.add(p.toLowerCase())
          next.push(p)
        }
      }
      return next.slice(0, 15)
    })
    if (rawVal === undefined) setAgentTopicInput('')
  }

  const removeAgentTopic = (idx) => {
    setAgentTopicsList((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleGenerateTopicsPdf = async (e) => {
    e.preventDefault()
    const combined = [...agentTopicsList]
    if (agentTopicInput.trim()) {
      for (const p of agentTopicInput.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean)) {
        if (!combined.some((x) => x.toLowerCase() === p.toLowerCase())) {
          combined.push(p)
        }
      }
    }
    if (!combined.length) {
      setMessage({ type: 'warning', text: 'Please enter at least one topic name to generate your PDF.' })
      return
    }
    setAgentLoading(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await apiRequest('/api/notes/generate-topics-pdf', {
        method: 'POST',
        body: JSON.stringify({
          topics: combined,
          title: agentTitle.trim(),
          subject_name: agentSubjectName.trim() || 'General',
          style: agentStyle,
          instructions: agentInstructions.trim(),
        }),
      })
      setAgentPreview(res)
      setAgentTopicsList(combined)
      setAgentTopicInput('')
      if (res.ai_error) {
        setMessage({
          type: 'warning',
          text: `Generated PDF "${res.title}" in Offline Note Mode (${res.ai_error}). Saved in Stored Notes & ready to download or quiz!`,
        })
      } else {
        setMessage({
          type: 'success',
          text: `Generated PDF "${res.title}" with ${res.topics?.length || combined.length} topic(s) and stored it in your Notes Library!`,
        })
      }
      await revealStoredDocument(res.document)
    } catch (err) {
      setMessage({ type: 'danger', text: err.message })
    } finally {
      setAgentLoading(false)
    }
  }

  const subjectChoices = Array.from(
    new Set([
      ...subjects.map((s) => s.name),
      ...subjectSuggestions.map((s) => s.name),
    ])
  )

  return (
    <div>
      <div className="tabs">
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'library' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('library')}
        >
          <FileText size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Stored Notes ({documents.length})
        </button>
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'search-create' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('search-create')}
        >
          <Globe size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          Find Notes (Google Links) &amp; Generate Topic PDF
        </button>
        <button
          type="button"
          className={`tab-btn ${activeSubTab === 'summarizer' ? 'active' : ''}`}
          onClick={() => onChangeSubTab('summarizer')}
        >
          <Sparkles size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
          AI Summarizer
        </button>
      </div>

      {message.text && <div className={`alert alert-${message.type}`}>{message.text}</div>}

      {activeSubTab === 'summarizer' ? (
        <SummarizerPage preselectedDocId={preselectedDocId} />
      ) : activeSubTab === 'search-create' ? (
        <div>
          <div className="grid-2">
            {/* Topic Search: Google Download Links ONLY */}
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">
                    <Search size={18} color="var(--primary)" /> Search Topic for Google Note Links
                  </h3>
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                    Enter any topic name — returns direct Google links to download notes &amp; PDFs.
                  </span>
                </div>
              </div>

              <form onSubmit={handleSearchGoogleLinks} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div>
                  <label className="field-label">Topic Name</label>
                  <input
                    className="input"
                    placeholder="e.g. Photosynthesis, Eigenvalues, Deadlocks, World War II..."
                    value={linkTopic}
                    onChange={(e) => setLinkTopic(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="field-label">Subject (optional, refines Google search)</label>
                  <input
                    className="input"
                    placeholder="e.g. Biology, Mathematics, Operating Systems..."
                    value={linkSubject}
                    onChange={(e) => setLinkSubject(e.target.value)}
                  />
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button className="btn btn-primary" type="submit" disabled={searchingLinks}>
                    <Globe size={15} /> {searchingLinks ? 'Searching...' : 'Get Google Download Links'}
                  </button>
                  {linkTopic.trim() && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => {
                        addAgentTopic(linkTopic.trim())
                        if (!agentTitle.trim()) setAgentTitle(`${linkTopic.trim()} – Study PDF`)
                        if (linkSubject.trim()) setAgentSubjectName(linkSubject.trim())
                      }}
                    >
                      <Bot size={15} /> Add Topic to PDF Generator
                    </button>
                  )}
                </div>
              </form>

              {googleLinks.length > 0 && (
                <div style={{ marginTop: 18 }}>
                  <div className="field-label">
                    Google Download Links for &ldquo;{linksSearchedTopic}&rdquo;
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {googleLinks.map((item, idx) => (
                      <a
                        key={idx}
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{
                          padding: '12px 14px',
                          borderRadius: 10,
                          background: 'var(--surface-alt)',
                          border: '1px solid var(--border)',
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: 12,
                          textDecoration: 'none',
                          color: 'var(--text)',
                        }}
                      >
                        <div>
                          <div style={{ fontWeight: 600, fontSize: '0.9rem', color: 'var(--primary)' }}>
                            {item.label}
                          </div>
                          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                            {item.description}
                          </div>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                          <span className="badge badge-primary">{item.badge}</span>
                          <ExternalLink size={15} color="var(--primary)" />
                        </div>
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Generate PDF from Topic Names */}
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">
                    <Bot size={18} color="var(--accent)" /> Generate PDF Notes From Topic Names
                  </h3>
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                    Enter one or more topic names — generates a real downloadable PDF booklet and stores it in your Notes Library.
                  </span>
                </div>
              </div>

              <form onSubmit={handleGenerateTopicsPdf} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div>
                  <label className="field-label">Topic Names (comma or line separated, or click + Add)</label>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input
                      className="input"
                      placeholder="e.g. Photosynthesis, Cellular Respiration, Mitosis"
                      value={agentTopicInput}
                      onChange={(e) => setAgentTopicInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && agentTopicInput.trim()) {
                          e.preventDefault()
                          addAgentTopic()
                        }
                      }}
                    />
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => addAgentTopic()}>
                      <Plus size={14} /> Add
                    </button>
                  </div>
                  {agentTopicsList.length > 0 && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
                      {agentTopicsList.map((t, idx) => (
                        <span key={idx} className="badge badge-primary" style={{ gap: 6 }}>
                          {t}
                          <button
                            type="button"
                            onClick={() => removeAgentTopic(idx)}
                            style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0, display: 'inline-flex' }}
                            aria-label={`Remove ${t}`}
                          >
                            <X size={12} />
                          </button>
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                  <div>
                    <label className="field-label">PDF Document Name (optional)</label>
                    <input
                      className="input"
                      placeholder="Auto-named from topics if blank"
                      value={agentTitle}
                      onChange={(e) => setAgentTitle(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="field-label">Subject (Any Subject)</label>
                    <input
                      className="input"
                      list="subject-suggestions-list"
                      placeholder="e.g. Physics, Biology, History..."
                      value={agentSubjectName}
                      onChange={(e) => setAgentSubjectName(e.target.value)}
                    />
                    <datalist id="subject-suggestions-list">
                      {subjectChoices.map((s) => (
                        <option key={s} value={s} />
                      ))}
                    </datalist>
                  </div>
                </div>

                <div>
                  <label className="field-label">Note Style</label>
                  <select className="select" value={agentStyle} onChange={(e) => setAgentStyle(e.target.value)}>
                    {(noteStyles.length
                      ? noteStyles
                      : [
                          { id: 'comprehensive', label: 'Comprehensive Study Notes' },
                          { id: 'exam_prep', label: 'Exam Revision Sheet' },
                          { id: 'concise', label: 'Quick Summary Notes' },
                          { id: 'beginner', label: 'Beginner Friendly (ELI12)' },
                          { id: 'definitions', label: 'Key Terms & Definitions' },
                        ]
                    ).map((st) => (
                      <option key={st.id} value={st.id}>
                        {st.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="field-label">Focus / Extra Instructions (optional)</label>
                  <input
                    className="input"
                    placeholder="e.g. Include worked numerical examples and key formulas"
                    value={agentInstructions}
                    onChange={(e) => setAgentInstructions(e.target.value)}
                  />
                </div>

                <button className="btn btn-primary" type="submit" disabled={agentLoading}>
                  <Sparkles size={16} /> {agentLoading ? 'Generating PDF Notes...' : 'Generate & Save PDF Notes'}
                </button>
              </form>

              {agentPreview && (
                <div style={{ marginTop: 18 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, gap: 8, flexWrap: 'wrap' }}>
                    <div>
                      <strong>{agentPreview.title}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                        Saved as PDF under {agentPreview.subject_name} • {agentPreview.document?.page_count || 1} page(s)
                      </div>
                    </div>
                    {agentPreview.document && (
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <a
                          className="btn btn-secondary btn-sm"
                          href={getDownloadUrl(`/api/notes/documents/${agentPreview.document.id}/file`)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <Download size={14} /> Download PDF
                        </a>
                        <button
                          type="button"
                          className="btn btn-success btn-sm"
                          onClick={() => onQuizDocument && onQuizDocument(agentPreview.document.id)}
                        >
                          <CheckSquare size={14} /> Quiz This PDF
                        </button>
                      </div>
                    )}
                  </div>
                  <div
                    style={{
                      maxHeight: 280,
                      overflowY: 'auto',
                      padding: 12,
                      borderRadius: 10,
                      background: 'var(--surface-alt)',
                      border: '1px solid var(--border)',
                    }}
                  >
                    <MarkdownBlock text={agentPreview.content} />
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div>
          <div className="grid-2">
            {/* Upload or Paste Notes */}
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">
                  <Upload size={18} color="var(--primary)" /> Store PDF or Pasted Notes
                </h3>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onChangeSubTab('search-create')}
                >
                  <Bot size={14} /> Search Google / Agent Notes
                </button>
              </div>

              <div className="tabs">
                <button
                  type="button"
                  className={`tab-btn ${uploadMode === 'file' ? 'active' : ''}`}
                  onClick={() => setUploadMode('file')}
                >
                  Upload PDF / TXT
                </button>
                <button
                  type="button"
                  className={`tab-btn ${uploadMode === 'paste' ? 'active' : ''}`}
                  onClick={() => setUploadMode('paste')}
                >
                  Paste Notes Manually
                </button>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 12 }}>
                <div>
                  <label className="field-label">Subject (Any Subject)</label>
                  <select className="select" value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
                    {subjects.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label">Topic / Unit Tag (optional)</label>
                  <input
                    className="input"
                    placeholder="e.g. Chapter 4, Thermodynamics..."
                    value={categoryTag}
                    onChange={(e) => setCategoryTag(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
                <input
                  className="input"
                  list="add-subject-suggestions"
                  placeholder="Add any subject (e.g. Physics, History, DBMS)..."
                  value={newSubject}
                  onChange={(e) => setNewSubject(e.target.value)}
                />
                <datalist id="add-subject-suggestions">
                  {subjectSuggestions.map((s) => (
                    <option key={s.name} value={s.name} />
                  ))}
                </datalist>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleCreateSubject()}>
                  <Plus size={14} /> Add Subject
                </button>
              </div>

              {uploadMode === 'file' ? (
                <form onSubmit={handleUploadFile} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div>
                    <label className="field-label">Give This PDF / Document a Name</label>
                    <input
                      className="input"
                      placeholder="e.g. Thermodynamics Lecture 1, Cell Biology Notes..."
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="field-label">Select PDF or TXT File (text-based PDFs)</label>
                    <input
                      ref={fileInputRef}
                      className="input"
                      type="file"
                      accept=".pdf,.txt,.md"
                      onChange={(e) => {
                        const picked = e.target.files?.[0] || null
                        setFile(picked)
                        if (picked && !title.trim()) {
                          setTitle(picked.name.replace(/\.[^/.]+$/, ''))
                        }
                      }}
                    />
                  </div>
                  <button className="btn btn-primary" type="submit" disabled={loading}>
                    <Upload size={16} /> {loading ? 'Extracting & Storing...' : 'Store Document & Extract Topics'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handlePasteNotes} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div>
                    <label className="field-label">Give These Pasted Notes a Name</label>
                    <input
                      className="input"
                      placeholder="e.g. Linear Algebra Eigenvalues Notes"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="field-label">Paste Notes Content</label>
                    <textarea
                      className="textarea"
                      rows={6}
                      placeholder="Paste lecture notes, definitions, formulas, or textbook excerpts from any subject..."
                      value={pasteContent}
                      onChange={(e) => setPasteContent(e.target.value)}
                      required
                    />
                  </div>
                  <button className="btn btn-primary" type="submit" disabled={loading}>
                    <Plus size={16} /> {loading ? 'Saving...' : 'Store Pasted Notes'}
                  </button>
                </form>
              )}
            </div>

            {/* Document Viewer & Extracted Topics */}
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">
                  <FileText size={18} color="var(--accent)" /> Stored Document Viewer &amp; Topics
                </h3>
              </div>
              {!selectedDoc ? (
                <div style={{ color: 'var(--text-muted)', padding: '24px 8px', textAlign: 'center' }}>
                  Every PDF, pasted note, or AI-created note is stored once and accessible everywhere (Quiz, Flashcards, Ask Buddy, Planner). Select any document below to inspect it.
                </div>
              ) : (
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 8, flexWrap: 'wrap' }}>
                    <div>
                      <h4 style={{ fontSize: '1.05rem' }}>{selectedDoc.title}</h4>
                      <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                        {selectedDoc.subject_name} • {selectedDoc.word_count} words • {selectedDoc.page_count} page(s)
                      </span>
                    </div>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      {selectedDoc.file_type === 'pdf' && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={async () => {
                            const next = !showPdfPreview
                            setShowPdfPreview(next)
                            if (next && !pdfPreviewUrl && selectedDoc?.id) {
                              try {
                                const blobUrl = await fetchDocumentBlobUrl(selectedDoc.id)
                                setPdfPreviewUrl(blobUrl)
                              } catch {
                                setPdfPreviewUrl(getDownloadUrl(`/api/notes/documents/${selectedDoc.id}/file`))
                              }
                            }
                          }}
                        >
                          <Eye size={14} /> {showPdfPreview ? 'Show Text' : 'Preview PDF'}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openUpdateDocModal(selectedDoc)}
                      >
                        <RefreshCw size={14} /> Update PDF
                      </button>
                      <a
                        className="btn btn-secondary btn-sm"
                        href={getDownloadUrl(`/api/notes/documents/${selectedDoc.id}/file`)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <Download size={14} /> Open File
                      </a>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => onSelectDocForSummarizer(selectedDoc.id)}
                      >
                        <Sparkles size={14} /> Summarize
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => onQuizDocument && onQuizDocument(selectedDoc.id)}
                      >
                        <CheckSquare size={14} /> Quiz This
                      </button>
                    </div>
                  </div>

                  {selectedDoc.chapters?.length > 0 && (
                    <div style={{ marginBottom: 10 }}>
                      <div className="field-label">Detected Sections</div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                        {selectedDoc.chapters.map((c, i) => (
                          <span key={i} className="badge badge-primary">{c}</span>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedDoc.topics?.length > 0 && (
                    <div style={{ marginBottom: 12 }}>
                      <div className="field-label">Topics Accessible Across Website</div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                        {selectedDoc.topics.map((t, i) => (
                          <span key={i} className="badge badge-success">{t}</span>
                        ))}
                      </div>
                    </div>
                  )}

                  {showPdfPreview && selectedDoc.file_type === 'pdf' ? (
                    <iframe
                      title={`PDF Preview - ${selectedDoc.title}`}
                      src={pdfPreviewUrl || getDownloadUrl(`/api/notes/documents/${selectedDoc.id}/file`)}
                      style={{
                        width: '100%',
                        height: 360,
                        border: '1px solid var(--border)',
                        borderRadius: 10,
                        background: '#ffffff',
                      }}
                    />
                  ) : (
                    <div
                      style={{
                        maxHeight: 260,
                        overflowY: 'auto',
                        padding: 12,
                        background: 'var(--surface-alt)',
                        borderRadius: 10,
                        border: '1px solid var(--border)',
                        whiteSpace: 'pre-wrap',
                        fontSize: '0.85rem',
                      }}
                    >
                      {selectedDoc.extracted_text}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Stored Notes Library */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">My Stored Notes Library ({documents.length})</h3>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                <div style={{ position: 'relative', minWidth: 220 }}>
                  <Search size={15} style={{ position: 'absolute', left: 10, top: 12, color: 'var(--text-muted)' }} />
                  <input
                    className="input"
                    style={{ paddingLeft: 32 }}
                    placeholder="Search by note name, topic, or keyword..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                </div>
                <select className="select" style={{ width: 'auto' }} value={filterSubjectId} onChange={(e) => setFilterSubjectId(e.target.value)}>
                  <option value="">All Subjects</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
              </div>
            </div>

            {documents.length === 0 ? (
              <p style={{ color: 'var(--text-muted)' }}>
                No notes stored yet. Upload a PDF/TXT, paste notes above, or create notes with the AI Agent in the Search &amp; Create tab!
              </p>
            ) : (
              <div className="grid-3">
                {documents.map((doc) => (
                  <div
                    key={doc.id}
                    style={{
                      padding: 16,
                      borderRadius: 12,
                      background: 'var(--surface-alt)',
                      border: '1px solid var(--border)',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 6 }}>
                        <span className="badge badge-primary">{doc.file_type.toUpperCase()}</span>
                        <span style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>{doc.word_count} words</span>
                      </div>

                      {renamingId === doc.id ? (
                        <div style={{ display: 'flex', gap: 6, marginBottom: 6 }}>
                          <input
                            className="input"
                            value={renameValue}
                            onChange={(e) => setRenameValue(e.target.value)}
                            autoFocus
                          />
                          <button type="button" className="btn btn-success btn-sm" onClick={() => handleSaveRename(doc.id)}>
                            <Check size={14} />
                          </button>
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setRenamingId(null)}>
                            <X size={14} />
                          </button>
                        </div>
                      ) : (
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 6 }}>
                          <h4 style={{ fontSize: '0.98rem', marginBottom: 4 }}>{doc.title}</h4>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            style={{ padding: '2px 6px' }}
                            title="Rename document"
                            onClick={() => { setRenamingId(doc.id); setRenameValue(doc.title) }}
                          >
                            <Edit3 size={12} />
                          </button>
                        </div>
                      )}

                      <div style={{ fontSize: '0.78rem', color: 'var(--primary)', marginBottom: 6 }}>
                        {doc.subject_name}{doc.module_name && doc.module_name !== doc.subject_name && doc.module_name !== 'General' ? ` • ${doc.module_name}` : ''}
                      </div>

                      {doc.topics?.length > 0 && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 8 }}>
                          {doc.topics.slice(0, 4).map((t, i) => (
                            <span key={i} className="badge badge-success" style={{ fontSize: '0.7rem' }}>{t}</span>
                          ))}
                          {doc.topics.length > 4 && (
                            <span className="badge badge-neutral" style={{ fontSize: '0.7rem' }}>+{doc.topics.length - 4} more</span>
                          )}
                        </div>
                      )}

                      <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)', margin: 0 }}>{doc.preview}</p>
                    </div>

                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <button type="button" className="btn btn-secondary btn-sm" style={{ flex: 1 }} onClick={() => handleViewDoc(doc.id, doc.file_type === 'pdf')}>
                        <Eye size={14} /> View
                      </button>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => openUpdateDocModal(doc)} title="Update PDF / details">
                        <RefreshCw size={14} />
                      </button>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => onSelectDocForSummarizer(doc.id)} title="Summarize">
                        <Sparkles size={14} />
                      </button>
                      <button type="button" className="btn btn-primary btn-sm" style={{ flex: 1 }} onClick={() => onQuizDocument && onQuizDocument(doc.id)}>
                        <CheckSquare size={14} /> Quiz
                      </button>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => setConfirmDeleteDoc(doc)} title="Delete document">
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(confirmDeleteDoc)}
        title="Delete Stored Note?"
        message={confirmDeleteDoc ? `Delete "${confirmDeleteDoc.title}" from your Notes Library? Existing quiz history will remain, but this document will be removed.` : ''}
        confirmLabel="Delete Note"
        onConfirm={async () => {
          if (confirmDeleteDoc) {
            await handleDelete(confirmDeleteDoc.id)
            setConfirmDeleteDoc(null)
          }
        }}
        onCancel={() => setConfirmDeleteDoc(null)}
      />

      {editingDoc && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          onClick={() => { if (!updatingDoc) { setEditingDoc(null); setEditFile(null) } }}
        >
          <div className="modal-card" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 style={{ margin: 0 }}>Update PDF / Document Details</h3>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => { setEditingDoc(null); setEditFile(null) }}
              >
                <X size={14} />
              </button>
            </div>
            <form onSubmit={handleUpdateDocument} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <label className="field-label">Document Name</label>
                <input
                  className="input"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  required
                />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label className="field-label">Subject</label>
                  <select className="select" value={editSubjectId} onChange={(e) => setEditSubjectId(e.target.value)}>
                    {subjects.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="field-label">Topic / Unit Tag</label>
                  <input
                    className="input"
                    value={editModuleName}
                    onChange={(e) => setEditModuleName(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <label className="field-label">Replace PDF / TXT File (optional)</label>
                <input
                  className="input"
                  type="file"
                  accept=".pdf,.txt,.md"
                  onChange={(e) => setEditFile(e.target.files?.[0] || null)}
                />
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  Leave empty to keep the current file and only update details.
                </span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => { setEditingDoc(null); setEditFile(null) }}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={updatingDoc}>
                  <RefreshCw size={14} /> {updatingDoc ? 'Updating...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
