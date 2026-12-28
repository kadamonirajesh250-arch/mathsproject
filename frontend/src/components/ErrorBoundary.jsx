import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: error?.message || 'Unexpected application error' }
  }

  componentDidCatch(error) {
    console.error('[StudyBuddy UI Error]', error)
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children
    }
    return (
      <div className="auth-wrapper">
        <div className="auth-card" style={{ maxWidth: 460 }}>
          <h2 style={{ marginBottom: 8 }}>StudyBuddy Needs a Quick Refresh</h2>
          <p style={{ fontSize: '0.9rem', color: 'var(--text-muted)', marginBottom: 14 }}>
            A newer version was deployed or a display error occurred ({this.state.message}).
          </p>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => window.location.reload()}
            >
              Reload Page
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                localStorage.removeItem('study_buddy_token')
                window.location.href = '/'
              }}
            >
              Reset Session &amp; Sign In
            </button>
          </div>
        </div>
      </div>
    )
  }
}
