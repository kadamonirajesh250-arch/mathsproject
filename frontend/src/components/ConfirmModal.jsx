import React, { useEffect } from 'react'
import { AlertTriangle, X } from 'lucide-react'

export default function ConfirmModal({
  open,
  title = 'Confirm Action',
  message = 'Are you sure you want to continue?',
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  loading = false,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => {
      if (e.key === 'Escape' && !loading) onCancel?.()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, loading, onCancel])

  if (!open) return null

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
      onClick={() => { if (!loading) onCancel?.() }}
    >
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              className="kpi-icon"
              style={{
                width: 36,
                height: 36,
                borderRadius: 10,
                background: variant === 'danger' ? 'var(--danger-soft)' : 'var(--warning-soft)',
                color: variant === 'danger' ? 'var(--danger)' : 'var(--warning)',
              }}
            >
              <AlertTriangle size={18} />
            </div>
            <h3 id="confirm-modal-title" style={{ fontSize: '1.05rem' }}>{title}</h3>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ padding: 6 }}
            onClick={onCancel}
            disabled={loading}
            aria-label="Close dialog"
          >
            <X size={15} />
          </button>
        </div>

        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', margin: '10px 0 20px' }}>
          {message}
        </p>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={loading}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={`btn ${variant === 'danger' ? 'btn-danger' : 'btn-primary'}`}
            style={variant === 'danger' ? { background: 'var(--danger)', color: '#fff' } : undefined}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading ? 'Processing...' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
