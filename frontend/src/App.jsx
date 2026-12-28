import React, { Suspense, lazy, useEffect, useState } from 'react'
import { Menu, Sparkles } from 'lucide-react'
import { apiRequest, getStoredToken, setStoredToken } from './api/client'
import AuthScreen from './components/AuthScreen'
import Sidebar, { NAV_ITEMS } from './components/Sidebar'

function lazyWithRetry(importer) {
  return lazy(() =>
    importer().catch((err) => {
      const key = 'studybuddy_chunk_reloaded'
      if (!sessionStorage.getItem(key)) {
        sessionStorage.setItem(key, '1')
        window.location.reload()
        return new Promise(() => {})
      }
      sessionStorage.removeItem(key)
      throw err
    })
  )
}

const DashboardPage = lazyWithRetry(() => import('./pages/DashboardPage'))
const NotesLibraryPage = lazyWithRetry(() => import('./pages/NotesLibraryPage'))
const ConceptNotebookPage = lazyWithRetry(() => import('./pages/ConceptNotebookPage'))
const AskBuddyPage = lazyWithRetry(() => import('./pages/AskBuddyPage'))
const StudyPlannerPage = lazyWithRetry(() => import('./pages/StudyPlannerPage'))
const PracticeHubPage = lazyWithRetry(() => import('./pages/PracticeHubPage'))
const EducatorQuizPage = lazyWithRetry(() => import('./pages/EducatorQuizPage'))
const ProgressHubPage = lazyWithRetry(() => import('./pages/ProgressHubPage'))
const SettingsPage = lazyWithRetry(() => import('./pages/SettingsPage'))

export default function App() {
  const [user, setUser] = useState(null)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [authNotice, setAuthNotice] = useState('')
  const [activeTab, setActiveTab] = useState('dashboard')
  const [notesSubTab, setNotesSubTab] = useState('library') // library | search-create | summarizer
  const [practiceSubTab, setPracticeSubTab] = useState('quiz') // quiz | flashcards
  const [progressSubTab, setProgressSubTab] = useState('overview') // overview | weak-topics

  const [theme, setTheme] = useState(() => localStorage.getItem('study_buddy_theme') || 'light')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [preselectedDocId, setPreselectedDocId] = useState(null)
  const [weakQuizTrigger, setWeakQuizTrigger] = useState(false)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('study_buddy_theme', theme)
  }, [theme])

  useEffect(() => {
    const handleUnauthorized = (ev) => {
      setStoredToken('')
      setUser(null)
      setAuthNotice(ev?.detail || 'Your session expired. Please sign in again.')
    }
    window.addEventListener('studybuddy:unauthorized', handleUnauthorized)
    return () => window.removeEventListener('studybuddy:unauthorized', handleUnauthorized)
  }, [])

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setCheckingAuth(false)
      return
    }
    apiRequest('/api/auth/me', { skipUnauthorizedEvent: true })
      .then((res) => {
        setUser(res.user)
        if (res.user?.preferred_theme) {
          setTheme(res.user.preferred_theme)
        }
      })
      .catch(() => {
        setStoredToken('')
        setUser(null)
        setAuthNotice('')
      })
      .finally(() => setCheckingAuth(false))
  }, [])

  const navigateTo = (target) => {
    if (target === 'summarizer') {
      setNotesSubTab('summarizer')
      setActiveTab('notes')
      return
    }
    if (target === 'search-create') {
      setNotesSubTab('search-create')
      setActiveTab('notes')
      return
    }
    if (target === 'quiz') {
      setPracticeSubTab('quiz')
      setActiveTab('practice')
      return
    }
    if (target === 'flashcards') {
      setPracticeSubTab('flashcards')
      setActiveTab('practice')
      return
    }
    if (target === 'weak-topics') {
      setProgressSubTab('weak-topics')
      setActiveTab('progress')
      return
    }
    setActiveTab(target)
  }

  const handleToggleTheme = async () => {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    if (user) {
      try {
        const res = await apiRequest('/api/auth/settings', {
          method: 'PUT',
          body: JSON.stringify({ preferred_theme: next }),
        })
        if (res.token) setStoredToken(res.token)
        setUser(res.user)
      } catch {
        // Ignore if offline
      }
    }
  }

  const handleLogout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' })
    } catch {
      // Ignore
    }
    setStoredToken('')
    setUser(null)
    setActiveTab('dashboard')
  }

  const handlePracticeWeakTopics = () => {
    setWeakQuizTrigger(true)
    setPracticeSubTab('quiz')
    setActiveTab('practice')
  }

  if (checkingAuth) {
    return (
      <div className="auth-wrapper">
        <div className="card">Loading StudyBuddy...</div>
      </div>
    )
  }

  if (!user) {
    return (
      <AuthScreen
        initialNotice={authNotice}
        onAuthenticated={(u) => {
          setAuthNotice('')
          setUser(u)
          setActiveTab('dashboard')
          if (u?.preferred_theme) setTheme(u.preferred_theme)
        }}
      />
    )
  }

  const currentNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0]

  return (
    <div className="app-shell">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={navigateTo}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        user={user}
        onLogout={handleLogout}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={20} />
            </button>
            <div>
              <h1 style={{ fontSize: '1.2rem', fontWeight: 700 }}>{currentNav.label}</h1>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Welcome back, {user.name}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span className="badge badge-primary">
              {user.role === 'educator' ? 'Educator' : 'Learner'}
            </span>
            <span className={`badge ${user.gemini_configured ? 'badge-success' : 'badge-warning'}`}>
              <Sparkles size={13} />
              {user.gemini_configured ? 'Gemini AI Active' : 'Offline Note Mode'}
            </span>
          </div>
        </header>

        <div className="page-content page-fade" key={activeTab}>
          <Suspense fallback={<div className="card">Loading workspace...</div>}>
            {activeTab === 'dashboard' && (
              <DashboardPage
                onNavigate={navigateTo}
                onPracticeWeakTopics={handlePracticeWeakTopics}
              />
            )}
            {activeTab === 'notes' && (
              <NotesLibraryPage
                activeSubTab={notesSubTab}
                onChangeSubTab={setNotesSubTab}
                preselectedDocId={preselectedDocId}
                onSelectDocForSummarizer={(docId) => {
                  setPreselectedDocId(docId)
                  setNotesSubTab('summarizer')
                }}
                onQuizDocument={(docId) => {
                  setPreselectedDocId(docId)
                  setPracticeSubTab('quiz')
                  setActiveTab('practice')
                }}
              />
            )}
            {activeTab === 'notebook' && (
              <ConceptNotebookPage
                onQuizDocument={(docId) => {
                  setPreselectedDocId(docId)
                  setPracticeSubTab('quiz')
                  setActiveTab('practice')
                }}
              />
            )}
            {activeTab === 'chat' && <AskBuddyPage />}
            {activeTab === 'practice' && (
              <PracticeHubPage
                activeSubTab={practiceSubTab}
                onChangeSubTab={setPracticeSubTab}
                preselectedDocId={preselectedDocId}
                weakTopicsMode={weakQuizTrigger}
                onResetWeakMode={() => setWeakQuizTrigger(false)}
              />
            )}
            {activeTab === 'educator' && user.role === 'educator' && (
              <EducatorQuizPage />
            )}
            {activeTab === 'progress' && (
              <ProgressHubPage
                activeSubTab={progressSubTab}
                onChangeSubTab={setProgressSubTab}
                onPracticeWeakTopics={handlePracticeWeakTopics}
              />
            )}
            {activeTab === 'planner' && <StudyPlannerPage />}
            {activeTab === 'settings' && (
              <SettingsPage
                user={user}
                onUserUpdated={setUser}
                theme={theme}
                onToggleTheme={handleToggleTheme}
                onLogout={handleLogout}
                onNavigate={navigateTo}
              />
            )}
          </Suspense>
        </div>
      </main>
    </div>
  )
}
